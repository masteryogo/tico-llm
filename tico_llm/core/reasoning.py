"""Reasoning control, <think> stream parsing, and thinking budget guards for local LLMs.

Inspired by frontier reasoning controls (OpenAI ``reasoning.effort``, Anthropic
``thinking.budget_tokens``, Qwen ``enable_thinking`` / ``thinking_budget``),
adapted for memory-constrained local GGUF runtimes where runaway chain-of-thought
loops can exhaust ``ctx_size`` or ``max_tokens`` before emitting an answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

ReasoningEffort = Literal["none", "low", "medium", "high"]

_EFFORT_BUDGET_TOKENS: dict[ReasoningEffort, int] = {
    "none": 0,
    "low": 256,
    "medium": 768,
    "high": 2048,
}

#: Conservative chars-per-token estimate used by the streaming hard budget guard.
_CHARS_PER_TOKEN = 4

_OPEN_TAG = "<think>"
_CLOSE_TAG = "</think>"

_THINK_BLOCK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"<think>(.*)$", re.DOTALL)

#: Substrings identifying models with native hybrid/explicit thinking templates.
_HYBRID_THINKING_HINTS = ("qwen3", "qwq", "deepseek-r1", "r1-distill")


def is_hybrid_thinking_model(model_id: str | None) -> bool:
    """Return True if *model_id* likely supports native ``enable_thinking`` templates."""
    if not model_id:
        return False
    low = model_id.lower()
    return any(hint in low for hint in _HYBRID_THINKING_HINTS)


def default_thinking_budget(
    effort: ReasoningEffort,
    ctx_size: int | None = None,
) -> int:
    """Resolve a safe thinking token ceiling for *effort* and the active ``ctx_size``."""
    base = _EFFORT_BUDGET_TOKENS.get(effort, 768)
    if base == 0:
        return 0
    if ctx_size is not None and ctx_size > 0:
        # Never let thinking consume more than 35% of the model's context window.
        cap = max(128, int(ctx_size * 0.35))
        return min(base, cap)
    return base


def apply_reasoning_to_payload(
    payload: dict[str, Any],
    effort: ReasoningEffort | None,
    *,
    thinking_budget: int | None = None,
    model_id: str | None = None,
) -> dict[str, Any]:
    """Return a copy of *payload* annotated with local thinking template flags.

    For hybrid thinking models (e.g. Qwen3 running on llama-server), sets
    ``chat_template_kwargs.enable_thinking`` so ``effort="none"`` disables CoT
    cleanly without mutating user prose. Does not send non-standard fields that
    would break unrelated cloud endpoints unless explicitly hybrid-local.
    """
    out = dict(payload)
    if effort is None:
        return out

    target_model = model_id or str(out.get("model") or "")
    if is_hybrid_thinking_model(target_model):
        kwargs = dict(out.get("chat_template_kwargs") or {})
        kwargs["enable_thinking"] = effort != "none"
        out["chat_template_kwargs"] = kwargs

    if (
        thinking_budget is not None
        and thinking_budget > 0
        and is_hybrid_thinking_model(target_model)
    ):
        out["thinking_budget"] = thinking_budget

    return out


def strip_thinking_blocks(text: str) -> tuple[str, str]:
    """Split ``<think>...</think>`` segments from visible text.

    Returns ``(reasoning, visible)``. Handles multiple blocks and an unclosed
    trailing ``<think>`` block (common when a small model hits ``max_tokens``
    mid-thought). Leaves text untouched when no ``<think>`` tag is present.
    """
    if not text or _OPEN_TAG not in text:
        return "", text

    thoughts: list[str] = []

    def _collect(match: re.Match[str]) -> str:
        body = match.group(1).strip()
        if body:
            thoughts.append(body)
        return ""

    remaining = _THINK_BLOCK_RE.sub(_collect, text)

    unclosed = _UNCLOSED_THINK_RE.search(remaining)
    if unclosed is not None:
        tail = unclosed.group(1).strip()
        if tail:
            thoughts.append(tail)
        remaining = remaining[: unclosed.start()]

    reasoning = "\n\n".join(thoughts).strip()
    visible = remaining.lstrip("\r\n").strip() if thoughts else remaining
    return reasoning, visible


def extract_message_reasoning(message: dict[str, Any]) -> tuple[str, str]:
    """Extract ``(reasoning, clean_content)`` from an assistant chat message dict.

    Supports both explicit ``message["reasoning_content"]`` (llama-server / Qwen /
    DeepSeek) and inline ``<think>...</think>`` tags inside ``message["content"]``.
    """
    explicit = message.get("reasoning_content")
    explicit_str = explicit.strip() if isinstance(explicit, str) else ""

    raw_content = message.get("content")
    if not isinstance(raw_content, str):
        return explicit_str, ""

    inline_reasoning, visible = strip_thinking_blocks(raw_content)
    if explicit_str and inline_reasoning:
        combined = f"{explicit_str}\n\n{inline_reasoning}"
    else:
        combined = explicit_str or inline_reasoning
    return combined, visible


def _partial_tag_suffix_len(buf: str, tag: str) -> int:
    """Return length of the longest suffix of *buf* that is a strict prefix of *tag*."""
    max_len = min(len(buf), len(tag) - 1)
    for size in range(max_len, 0, -1):
        if buf.endswith(tag[:size]):
            return size
    return 0


@dataclass
class ThinkingStreamParser:
    """Incremental parser separating thinking tokens from visible answer tokens.

    Handles both native ``reasoning_content`` deltas and inline ``<think>`` /
    ``</think>`` tags split arbitrarily across SSE chunks. Tracks thinking
    volume against ``budget_tokens`` and sets ``budget_exceeded`` if exceeded.
    """

    budget_tokens: int | None = None
    in_thinking: bool = False
    budget_exceeded: bool = False
    thinking_chars: int = 0
    _buffer: str = field(default="", init=False, repr=False)
    _trim_leading_newlines: bool = field(default=False, init=False, repr=False)

    @property
    def _budget_chars(self) -> int | None:
        if self.budget_tokens is None or self.budget_tokens <= 0:
            return None
        return self.budget_tokens * _CHARS_PER_TOKEN

    def _record_thinking(self, text: str) -> str:
        if not text:
            return ""
        limit = self._budget_chars
        if limit is None:
            self.thinking_chars += len(text)
            return text
        remaining = limit - self.thinking_chars
        if remaining <= 0:
            self.budget_exceeded = True
            return ""
        if len(text) >= remaining:
            self.thinking_chars += remaining
            self.budget_exceeded = True
            return text[:remaining]
        self.thinking_chars += len(text)
        return text

    def feed(
        self,
        content_delta: str | None = None,
        reasoning_delta: str | None = None,
    ) -> list[tuple[Literal["thinking", "content"], str]]:
        """Consume one SSE delta and return ordered ``(kind, text)`` emissions."""
        events: list[tuple[Literal["thinking", "content"], str]] = []

        if reasoning_delta:
            kept = self._record_thinking(reasoning_delta)
            if kept:
                events.append(("thinking", kept))

        if not content_delta:
            return events

        self._buffer += content_delta
        while self._buffer:
            if not self.in_thinking:
                if self._trim_leading_newlines:
                    stripped = self._buffer.lstrip("\r\n")
                    if not stripped:
                        self._buffer = ""
                        break
                    self._buffer = stripped
                    self._trim_leading_newlines = False
                idx = self._buffer.find(_OPEN_TAG)
                if idx != -1:
                    before = self._buffer[:idx]
                    if before:
                        events.append(("content", before))
                    self._buffer = self._buffer[idx + len(_OPEN_TAG) :]
                    self.in_thinking = True
                    continue
                hold = _partial_tag_suffix_len(self._buffer, _OPEN_TAG)
                emit_len = len(self._buffer) - hold
                if emit_len > 0:
                    events.append(("content", self._buffer[:emit_len]))
                    self._buffer = self._buffer[emit_len:]
                break
            else:
                idx = self._buffer.find(_CLOSE_TAG)
                if idx != -1:
                    thought = self._buffer[:idx]
                    kept = self._record_thinking(thought)
                    if kept:
                        events.append(("thinking", kept))
                    self._buffer = self._buffer[idx + len(_CLOSE_TAG) :]
                    self.in_thinking = False
                    self._trim_leading_newlines = True
                    continue
                hold = _partial_tag_suffix_len(self._buffer, _CLOSE_TAG)
                emit_len = len(self._buffer) - hold
                if emit_len > 0:
                    kept = self._record_thinking(self._buffer[:emit_len])
                    if kept:
                        events.append(("thinking", kept))
                    self._buffer = self._buffer[emit_len:]
                break

        return events

    def flush(self) -> list[tuple[Literal["thinking", "content"], str]]:
        """Flush any buffered partial tag fragment at end-of-stream."""
        if not self._buffer:
            return []
        rest = self._buffer
        self._buffer = ""
        if self.in_thinking:
            kept = self._record_thinking(rest)
            return [("thinking", kept)] if kept else []
        return [("content", rest)]
