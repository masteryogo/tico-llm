"""Exemplo Python tipado: construcao e validacao offline de payloads OpenAI.

Executa sem chamadas de rede usando os modelos Pydantic v2 derivados.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from schemas.derived.openai.models import (  # noqa: E402
    ChatMessage,
    CreateChatCompletionRequest,
    CreateResponseRequest,
    ReasoningConfig,
)


def build_chat_request() -> CreateChatCompletionRequest:
    return CreateChatCompletionRequest(
        model="gpt-4.1",
        messages=[
            ChatMessage(role="developer", content="Responda apenas em JSON valido."),
            ChatMessage(role="user", content="Liste 2 linguagens de programacao."),
        ],
        max_completion_tokens=256,
        stream=True,
        stream_options={"include_usage": True},
        response_format={"type": "json_object"},
    )


def build_responses_request() -> CreateResponseRequest:
    return CreateResponseRequest(
        model="o4-mini",
        instructions="Seja direto e tecnico.",
        input="Explique a diferenca entre SSE e WebSocket em 2 frases.",
        reasoning=ReasoningConfig(effort="low", summary="concise"),
        store=False,
        max_output_tokens=300,
    )


if __name__ == "__main__":
    chat_req = build_chat_request()
    resp_req = build_responses_request()
    print("=== Chat Completions Request (Validado) ===")
    print(json.dumps(chat_req.model_dump(exclude_none=True), indent=2, ensure_ascii=False))
    print("\n=== Responses API Request (Validado) ===")
    print(json.dumps(resp_req.model_dump(exclude_none=True), indent=2, ensure_ascii=False))
