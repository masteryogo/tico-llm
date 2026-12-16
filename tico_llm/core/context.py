"""Context budget management, head+tail tool truncation, and KV-cache-safe compaction.

Small local models typically run with ``ctx_size`` between 2,048 and 16,384 tokens.
Without active budget management, two verbose tool results can overflow the window,
evicting the user's original goal or invalidating the llama-server KV-cache prefix.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

_CHARS_PER_TOKEN = 4
_DEFAULT_MAX_TOOL_CHARS = 8000
_MIN_TOOL_CHARS = 1200


def estimate_tokens(text: str) -> int:
    """Fast deterministic token count approximation (~4 chars/token)."""
    if not text:
        return 0
    return max(1, (len(text) + _CHARS_PER_TOKEN - 1) // _CHARS_PER_TOKEN)


def _message_text_size(msg: dict[str, Any]) -> int:
    total = 16  # Role / framing overhead (~4 tokens)
    content = msg.get("content")
    if isinstance(content, str):
        total += len(content)
    elif isinstance(content, list):
        total += len(json.dumps(content, ensure_ascii=False))
    if msg.get("tool_calls"):
        total += len(json.dumps(msg["tool_calls"], ensure_ascii=False))
    if isinstance(msg.get("reasoning_content"), str):
        total += len(msg["reasoning_content"])
    return total


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate total prompt tokens across a list of OpenAI-shaped messages."""
    return sum(
        max(4, (_message_text_size(m) + _CHARS_PER_TOKEN - 1) // _CHARS_PER_TOKEN)
        for m in messages
    )


def tool_result_char_limit(ctx_size: int | None) -> int:
    """Compute a safe max char length for a single tool result given ``ctx_size``."""
    if ctx_size is None or ctx_size <= 0:
        return _DEFAULT_MAX_TOOL_CHARS
    # Cap one tool result to ~20% of the context window.
    scaled = int(ctx_size * 0.20 * _CHARS_PER_TOKEN)
    return max(_MIN_TOOL_CHARS, min(_DEFAULT_MAX_TOOL_CHARS, scaled))


def truncate_tool_output(
    text: str,
    *,
    ctx_size: int | None = None,
    max_chars: int | None = None,
) -> str:
    """Truncate a long tool output preserving both head (65%) and tail (35%).

    Keeping the tail is essential for CLI/code/test outputs where the actual
    error message or summary appears at the bottom.
    """
    limit = max_chars if max_chars is not None else tool_result_char_limit(ctx_size)
    if len(text) <= limit:
        return text
    omitted = len(text) - limit
    head_len = int(limit * 0.65)
    tail_len = max(0, limit - head_len)
    head = text[:head_len].rstrip()
    tail = text[-tail_len:].lstrip() if tail_len > 0 else ""
    if tail:
        return f"{head}\n...[truncated {omitted} chars]...\n{tail}"
    return f"{head}\n...[truncated {omitted} chars]"


class CompactionReport(BaseModel):
    """Telemetry describing whether and how a conversation was compacted."""

    compacted: bool = False
    before_tokens: int = 0
    after_tokens: int = 0
    folded_tool_results: int = 0
    dropped_turns: int = 0
    ctx_size: int = 0


def _fold_tool_content(content: str, preview_chars: int = 240) -> str:
    if len(content) <= preview_chars:
        return content
    head = content[: preview_chars // 2].strip().replace("\n", " ")
    tail = content[-(preview_chars // 2) :].strip().replace("\n", " ")
    return f"[compacted tool output ({len(content)} chars)] {head} ... {tail}"


def _group_atomic_turns(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group messages so an assistant tool_calls turn stays bound to its tool replies."""
    groups: list[list[dict[str, Any]]] = []
    i = 0
    n = len(messages)
    while i < n:
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            group = [msg]
            i += 1
            while i < n and messages[i].get("role") == "tool":
                group.append(messages[i])
                i += 1
            groups.append(group)
        else:
            groups.append([msg])
            i += 1
    return groups


class ContextBudgetManager:
    """KV-cache-friendly context compactor for local LLM loops."""

    def __init__(
        self,
        *,
        trigger_ratio: float = 0.75,
        reserved_output_tokens: int = 512,
    ) -> None:
        self.trigger_ratio = trigger_ratio
        self.reserved_output_tokens = reserved_output_tokens

    def compact_messages(
        self,
        messages: list[dict[str, Any]],
        *,
        ctx_size: int | None,
    ) -> tuple[list[dict[str, Any]], CompactionReport]:
        """Compact *messages* when estimated tokens exceed the safe budget.

        Invariants preserved:
        1. Leading ``system`` message is NEVER mutated (keeps llama-server KV-cache hot).
        2. The most recent tool round is kept intact.
        3. ``assistant(tool_calls)`` and its ``tool`` replies are never split apart.
        """
        before = estimate_messages_tokens(messages)
        if not ctx_size or ctx_size <= 0:
            return list(messages), CompactionReport(
                compacted=False, before_tokens=before, after_tokens=before, ctx_size=0
            )

        target_budget = max(256, int(ctx_size * self.trigger_ratio) - self.reserved_output_tokens)
        if before <= target_budget:
            return list(messages), CompactionReport(
                compacted=False, before_tokens=before, after_tokens=before, ctx_size=ctx_size
            )

        working = [dict(m) for m in messages]
        folded_tools = 0

        # Stage 1: Fold older tool_result messages (keep the final contiguous tool block intact).
        last_tool_block_start = len(working)
        idx = len(working) - 1
        while idx >= 0 and working[idx].get("role") == "tool":
            last_tool_block_start = idx
            idx -= 1

        for j in range(last_tool_block_start):
            if working[j].get("role") == "tool" and isinstance(working[j].get("content"), str):
                original = working[j]["content"]
                folded = _fold_tool_content(original)
                if folded != original:
                    working[j]["content"] = folded
                    folded_tools += 1

        after_stage1 = estimate_messages_tokens(working)
        if after_stage1 <= target_budget:
            return working, CompactionReport(
                compacted=folded_tools > 0,
                before_tokens=before,
                after_tokens=after_stage1,
                folded_tool_results=folded_tools,
                dropped_turns=0,
                ctx_size=ctx_size,
            )

        # Stage 2: Drop oldest intermediate atomic turns while preserving:
        # - leading system message (KV-cache prefix)
        # - first user message (original objective)
        # - most recent turns that fit in budget
        prefix: list[dict[str, Any]] = []
        body_start = 0
        if working and working[0].get("role") == "system":
            prefix.append(working[0])
            body_start = 1
        if body_start < len(working) and working[body_start].get("role") == "user":
            prefix.append(working[body_start])
            body_start += 1

        tail_groups = _group_atomic_turns(working[body_start:])
        kept_tail: list[list[dict[str, Any]]] = []
        dropped_turns = 0

        # Always keep at least the latest turn group.
        if tail_groups:
            kept_tail.append(tail_groups[-1])
            for group in reversed(tail_groups[:-1]):
                candidate = prefix + [m for g in [group, *kept_tail] for m in g]
                if estimate_messages_tokens(candidate) <= target_budget:
                    kept_tail.insert(0, group)
                else:
                    dropped_turns += 1

        result = list(prefix)
        if dropped_turns > 0:
            result.append(
                {
                    "role": "user",
                    "content": (
                        f"[Context compacted: {dropped_turns} earlier intermediate turn(s) "
                        "omitted to fit local context window. Continue from the remaining context.]"
                    ),
                }
            )
        for group in kept_tail:
            result.extend(group)

        after = estimate_messages_tokens(result)
        return result, CompactionReport(
            compacted=True,
            before_tokens=before,
            after_tokens=after,
            folded_tool_results=folded_tools,
            dropped_turns=dropped_turns,
            ctx_size=ctx_size,
        )
