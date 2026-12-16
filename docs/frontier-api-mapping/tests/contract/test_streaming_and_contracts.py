"""Testes de contrato para sequencias SSE, reconstrucao de tool calls e metadados de uso."""

from __future__ import annotations

import json

from conftest import FIXTURES_DIR, load_validator, parse_sse_file


def test_openai_chat_sse_tool_call_reassembly_and_done_sentinel() -> None:
    events = parse_sse_file(FIXTURES_DIR / "streaming" / "openai_chat_tool_call.sse")
    assert events[-1].data == "[DONE]"

    arg_fragments: dict[int, list[str]] = {}
    tool_names: dict[int, str] = {}
    finish_reason = None
    final_usage = None

    for ev in events[:-1]:
        assert ev.event is None, "OpenAI Chat SSE nao usa campo event nomeado"
        chunk = ev.json()
        assert chunk["object"] == "chat.completion.chunk"
        if chunk.get("usage"):
            final_usage = chunk["usage"]
            assert chunk["choices"] == []
            continue
        choice = chunk["choices"][0]
        if choice.get("finish_reason"):
            finish_reason = choice["finish_reason"]
        for tc in choice["delta"].get("tool_calls", []):
            idx = tc["index"]
            if "name" in tc.get("function", {}):
                tool_names[idx] = tc["function"]["name"]
            if "arguments" in tc.get("function", {}):
                arg_fragments.setdefault(idx, []).append(tc["function"]["arguments"])

    assert finish_reason == "tool_calls"
    assert tool_names[0] == "get_weather"
    assert json.loads("".join(arg_fragments[0])) == {"city": "SP"}
    assert final_usage == {"prompt_tokens": 32, "completion_tokens": 14, "total_tokens": 46}


def test_openai_responses_sse_ordering_and_reconciliation() -> None:
    events = parse_sse_file(FIXTURES_DIR / "streaming" / "openai_responses_text.sse")
    seq_numbers = [ev.json()["sequence_number"] for ev in events]
    assert seq_numbers == list(range(len(events))), "sequence_number deve ser estritamente sequencial"
    assert events[0].event == "response.created"
    assert events[-1].event == "response.completed"

    deltas = [
        ev.json()["delta"] for ev in events if ev.event == "response.output_text.delta"
    ]
    done_ev = next(ev.json() for ev in events if ev.event == "response.output_text.done")
    assert "".join(deltas) == done_ev["text"] == "Ola, mundo!"

    final_resp = events[-1].json()["response"]
    validator = load_validator("openai/responses_response.schema.json")
    assert list(validator.iter_errors(final_resp)) == []


def test_anthropic_sse_lifecycle_ping_and_thinking_signature() -> None:
    events = parse_sse_file(FIXTURES_DIR / "streaming" / "anthropic_thinking_and_text.sse")
    non_ping = [ev for ev in events if ev.event != "ping"]

    assert non_ping[0].event == "message_start"
    assert non_ping[-2].event == "message_delta"
    assert non_ping[-1].event == "message_stop"

    thinking_text = []
    signature_parts = []
    visible_text = []

    for ev in non_ping:
        payload = ev.json()
        assert payload["type"] == ev.event
        if ev.event == "content_block_delta":
            delta = payload["delta"]
            if delta["type"] == "thinking_delta":
                thinking_text.append(delta["thinking"])
            elif delta["type"] == "signature_delta":
                signature_parts.append(delta["signature"])
            elif delta["type"] == "text_delta":
                visible_text.append(delta["text"])

    assert "".join(thinking_text) == "Verificando a soma."
    assert "".join(signature_parts) == "sig_sse_valid_123=="
    assert "".join(visible_text) == "O resultado e 4."


def test_gemini_sse_chunks_validate_and_preserve_thought_signature() -> None:
    events = parse_sse_file(FIXTURES_DIR / "streaming" / "gemini_thought_and_text.sse")
    validator = load_validator("gemini/generate_content_response.schema.json")

    thoughts: list[str] = []
    texts: list[str] = []
    signatures: list[str] = []

    for ev in events:
        assert ev.data != "[DONE]"
        chunk = ev.json()
        assert list(validator.iter_errors(chunk)) == []
        for part in chunk["candidates"][0]["content"]["parts"]:
            if part.get("thought"):
                thoughts.append(part["text"])
            elif "text" in part:
                texts.append(part["text"])
            if "thoughtSignature" in part:
                signatures.append(part["thoughtSignature"])

    assert "".join(thoughts) == "Preciso somar 2 + 2."
    assert "".join(texts) == "O resultado e 4."
    assert signatures == ["c2lnX3BhcnRfMDE="]
    assert events[-1].json()["candidates"][0]["finishReason"] == "STOP"


def test_qwen_dashscope_native_sse_separates_reasoning_and_tolerates_null_string() -> None:
    events = parse_sse_file(FIXTURES_DIR / "streaming" / "qwen_dashscope_native_incremental.sse")
    validator = load_validator("qwen/dashscope_generation_response.schema.json")
    assert len(events) == 2
    assert all(ev.event == "result" for ev in events)

    first = events[0].json()
    second = events[1].json()
    assert list(validator.iter_errors(first)) == []
    assert list(validator.iter_errors(second)) == []
    assert first["output"]["choices"][0]["finish_reason"] == "null"
    assert first["output"]["choices"][0]["message"]["reasoning_content"] == "Calculando 2+2..."
    assert second["output"]["choices"][0]["finish_reason"] == "stop"
    assert second["output"]["choices"][0]["message"]["content"] == "O resultado e 4."
