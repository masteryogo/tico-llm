"""Exemplo Python tipado: construcao e validacao offline de payloads DashScope Native."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from schemas.derived.qwen.models import (  # noqa: E402
    DashScopeGenerationRequest,
    DashScopeInput,
    DashScopeMessage,
    DashScopeParameters,
)


def build_request() -> DashScopeGenerationRequest:
    return DashScopeGenerationRequest(
        model="qwen-plus",
        input=DashScopeInput(
            messages=[
                DashScopeMessage(role="system", content="Responda em portugues."),
                DashScopeMessage(role="user", content="O que e quantizacao Q4_K_M em GGUF?"),
            ]
        ),
        parameters=DashScopeParameters(
            result_format="message",
            incremental_output=True,
            enable_thinking=True,
            thinking_budget=2048,
            max_tokens=512,
        ),
    )


if __name__ == "__main__":
    req = build_request()
    print(json.dumps(req.model_dump(exclude_none=True), indent=2, ensure_ascii=False))
