"""Tests for context budget management, head+tail truncation, and KV-cache compaction."""

from __future__ import annotations

from tico_llm.core.context import (
    ContextBudgetManager,
    estimate_messages_tokens,
    tool_result_char_limit,
    truncate_tool_output,
)


def test_truncate_tool_output_preserves_head_and_tail() -> None:
    text = "HEADER_START\n" + ("x" * 5000) + "\nFINAL_ERROR: AssertionError"
    out = truncate_tool_output(text, max_chars=200)
    assert out.startswith("HEADER_START")
    assert "FINAL_ERROR: AssertionError" in out
    assert "truncated" in out


def test_tool_result_char_limit_scales_with_small_ctx_size() -> None:
    assert tool_result_char_limit(4096) < tool_result_char_limit(16384)
    assert tool_result_char_limit(2048) >= 1200


def test_compactor_preserves_system_prefix_and_folds_old_tool_results() -> None:
    system_msg = {"role": "system", "content": "You are a coding assistant."}
    big_old_tool = "A" * 4000
    recent_tool = "RECENT_OUTPUT_KEEP_ME"
    messages = [
        system_msg,
        {"role": "user", "content": "Analyze repo"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": big_old_tool},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c2",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "c2", "content": recent_tool},
    ]

    mgr = ContextBudgetManager(trigger_ratio=0.75, reserved_output_tokens=256)
    compacted, report = mgr.compact_messages(messages, ctx_size=1500)

    assert report.compacted is True
    assert report.folded_tool_results == 1
    assert report.after_tokens < report.before_tokens
    # Prefix stability invariant for llama-server KV-cache:
    assert compacted[0] == system_msg
    # Most recent tool output untouched:
    assert compacted[-1]["content"] == recent_tool


def test_compactor_drops_oldest_turns_without_splitting_tool_pairs() -> None:
    messages = [
        {"role": "system", "content": "System."},
        {"role": "user", "content": "Original goal."},
    ]
    for i in range(10):
        messages.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"c{i}",
                        "type": "function",
                        "function": {"name": "f", "arguments": "{}"},
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": f"c{i}",
                "content": f"Result {i} " + ("z" * 600),
            }
        )

    mgr = ContextBudgetManager(trigger_ratio=0.75, reserved_output_tokens=200)
    compacted, report = mgr.compact_messages(messages, ctx_size=800)

    assert report.compacted is True
    assert report.dropped_turns >= 1
    assert compacted[0]["role"] == "system"
    assert compacted[1]["content"] == "Original goal."
    # Every tool message still follows an assistant message with tool_calls (no orphan tool turns)
    for idx, msg in enumerate(compacted):
        if msg.get("role") == "tool":
            prev = compacted[idx - 1]
            assert prev.get("role") in {"assistant", "tool"}
    assert estimate_messages_tokens(compacted) < report.before_tokens
