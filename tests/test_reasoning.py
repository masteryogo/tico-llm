"""Tests for reasoning control, <think> stream parsing, and budget guards."""

from __future__ import annotations

from tico_llm.core.reasoning import (
    ThinkingStreamParser,
    apply_reasoning_to_payload,
    default_thinking_budget,
    extract_message_reasoning,
    is_hybrid_thinking_model,
    strip_thinking_blocks,
)


def test_default_thinking_budget_scales_with_ctx_size() -> None:
    assert default_thinking_budget("none", ctx_size=8192) == 0
    assert default_thinking_budget("low", ctx_size=8192) == 256
    assert default_thinking_budget("high", ctx_size=2048) == 716  # 35% of 2048
    assert default_thinking_budget("high", ctx_size=16384) == 2048


def test_apply_reasoning_to_payload_only_annotates_hybrid_models() -> None:
    qwen3 = apply_reasoning_to_payload(
        {"model": "qwen3-4b-q4", "messages": [{"role": "user", "content": "Oi"}]},
        "none",
    )
    assert qwen3["chat_template_kwargs"] == {"enable_thinking": False}

    qwen3_on = apply_reasoning_to_payload(
        {"model": "qwen3-4b-q4", "messages": [{"role": "user", "content": "Oi"}]},
        "medium",
        thinking_budget=512,
    )
    assert qwen3_on["chat_template_kwargs"] == {"enable_thinking": True}
    assert qwen3_on["thinking_budget"] == 512

    llama = apply_reasoning_to_payload(
        {"model": "llama3.2-1b-q4", "messages": [{"role": "user", "content": "Oi"}]},
        "high",
    )
    assert "chat_template_kwargs" not in llama
    assert not is_hybrid_thinking_model("llama3.2-1b-q4")


def test_strip_thinking_blocks_handles_closed_and_unclosed_tags() -> None:
    reasoning, visible = strip_thinking_blocks(
        "<think>Passo 1.\nPasso 2.</think>\nResposta final."
    )
    assert reasoning == "Passo 1.\nPasso 2."
    assert visible == "Resposta final."

    r2, v2 = strip_thinking_blocks("Texto sem think.")
    assert r2 == ""
    assert v2 == "Texto sem think."

    r3, v3 = strip_thinking_blocks("<think>Cortei no meio do raciocinio")
    assert r3 == "Cortei no meio do raciocinio"
    assert v3 == ""


def test_extract_message_reasoning_combines_explicit_and_inline() -> None:
    r, v = extract_message_reasoning(
        {"role": "assistant", "reasoning_content": "Planejando", "content": "Pronto."}
    )
    assert r == "Planejando"
    assert v == "Pronto."


def test_stream_parser_handles_split_tags_character_by_character() -> None:
    parser = ThinkingStreamParser()
    stream = "<think>Analisando 2+2.</think>\nO resultado e 4."
    thoughts: list[str] = []
    contents: list[str] = []

    for ch in stream:
        for kind, piece in parser.feed(content_delta=ch):
            if kind == "thinking":
                thoughts.append(piece)
            else:
                contents.append(piece)
    for kind, piece in parser.flush():
        if kind == "thinking":
            thoughts.append(piece)
        else:
            contents.append(piece)

    assert "".join(thoughts) == "Analisando 2+2."
    assert "".join(contents) == "O resultado e 4."
    assert not parser.in_thinking


def test_stream_parser_handles_native_reasoning_delta_and_budget_guard() -> None:
    parser = ThinkingStreamParser(budget_tokens=4)  # 16 chars max
    emitted = []
    emitted.extend(parser.feed(reasoning_delta="1234567890"))
    assert not parser.budget_exceeded
    emitted.extend(parser.feed(reasoning_delta="abcdefghij"))
    assert parser.budget_exceeded
    emitted.extend(parser.feed(content_delta="Resposta."))
    emitted.extend(parser.flush())

    thinking = "".join(t for k, t in emitted if k == "thinking")
    content = "".join(t for k, t in emitted if k == "content")
    assert len(thinking) == 16
    assert content == "Resposta."
