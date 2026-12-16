"""Testes de compatibilidade: modelos Pydantic v2, exemplos executaveis e invariantes semanticas."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from conftest import EXAMPLES_DIR, FIXTURES_DIR, MAPPING_ROOT, load_json

sys.path.insert(0, str(MAPPING_ROOT))

from schemas.derived.anthropic.models import CreateMessageRequest  # noqa: E402
from schemas.derived.gemini.models import GenerateContentRequest  # noqa: E402
from schemas.derived.openai.models import CreateChatCompletionRequest, CreateResponseRequest  # noqa: E402
from schemas.derived.qwen.models import DashScopeGenerationRequest  # noqa: E402


@pytest.mark.parametrize(
    "script_path",
    [
        EXAMPLES_DIR / "openai" / "validate_and_call.py",
        EXAMPLES_DIR / "anthropic" / "validate_and_call.py",
        EXAMPLES_DIR / "gemini" / "validate_and_call.py",
        EXAMPLES_DIR / "qwen" / "validate_and_call.py",
    ],
)
def test_python_examples_execute_offline(script_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"{script_path} failed: {proc.stderr}"
    assert proc.stdout.strip() != ""


def test_pydantic_models_reject_cross_lab_mismatches() -> None:
    # Anthropic exige max_tokens; OpenAI nao.
    with pytest.raises(ValidationError):
        CreateMessageRequest.model_validate(
            {"model": "claude-sonnet-4-5", "messages": [{"role": "user", "content": "Oi"}]}
        )

    # Gemini usa role 'model', nao 'assistant'.
    with pytest.raises(ValidationError):
        GenerateContentRequest.model_validate(
            {"contents": [{"role": "assistant", "parts": [{"text": "Oi"}]}]}
        )

    # OpenAI Chat rejeita campos Qwen nao-padrao (enable_thinking).
    with pytest.raises(ValidationError):
        CreateChatCompletionRequest.model_validate(
            {
                "model": "gpt-4.1",
                "messages": [{"role": "user", "content": "Oi"}],
                "enable_thinking": True,
            }
        )

    # OpenAI Responses valida payload valido.
    req = CreateResponseRequest.model_validate({"model": "o4-mini", "input": "Teste"})
    assert req.model == "o4-mini"

    # Qwen DashScope Native exige estrutura {model, input, parameters}.
    qwen_req = DashScopeGenerationRequest.model_validate(
        {"model": "qwen-plus", "input": {"prompt": "Ola"}}
    )
    assert qwen_req.input.prompt == "Ola"


def test_cross_lab_token_accounting_semantics() -> None:
    """Verifica diferenca semantica documentada entre Anthropic e OpenAI/Gemini no uso de cache."""
    responses = {
        item["id"]: item["payload"]
        for item in load_json(FIXTURES_DIR / "responses" / "all_labs_responses.json")["fixtures"]
    }

    # Anthropic: total input = input_tokens + cache_creation + cache_read
    ant_u = responses["anthropic_message_response_valid"]["usage"]
    ant_total_input = (
        ant_u["input_tokens"]
        + ant_u["cache_creation_input_tokens"]
        + ant_u["cache_read_input_tokens"]
    )
    assert ant_total_input == 500
    assert ant_u["input_tokens"] == 100  # Nao inclui os 400 tokens lidos do cache

    # OpenAI: tool call arguments e string JSON serializada; Anthropic e Gemini usam dict
    oai_tc = responses["openai_chat_response_valid"]["choices"][0]["message"]["tool_calls"][0]
    ant_tu = next(
        b for b in responses["anthropic_message_response_valid"]["content"] if b["type"] == "tool_use"
    )
    gem_fc = next(
        p["functionCall"]
        for p in responses["gemini_response_valid"]["candidates"][0]["content"]["parts"]
        if "functionCall" in p
    )
    assert isinstance(oai_tc["function"]["arguments"], str)
    assert isinstance(ant_tu["input"], dict)
    assert isinstance(gem_fc["args"], dict)
