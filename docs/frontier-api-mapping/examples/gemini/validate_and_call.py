"""Exemplo Python tipado: construcao e validacao offline de payloads Gemini v1beta."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from schemas.derived.gemini.models import (  # noqa: E402
    GeminiContent,
    GeminiPart,
    GenerateContentRequest,
    GenerationConfig,
    ThinkingConfig,
)


def build_request() -> GenerateContentRequest:
    return GenerateContentRequest(
        systemInstruction=GeminiContent(parts=[GeminiPart(text="Responda em JSON estruturado.")]),
        contents=[
            GeminiContent(
                role="user",
                parts=[GeminiPart(text="Classifique o sentimento: 'O servico ficou muito rapido.'")],
            )
        ],
        generationConfig=GenerationConfig(
            responseMimeType="application/json",
            responseSchema={
                "type": "OBJECT",
                "properties": {"sentiment": {"type": "STRING"}},
                "required": ["sentiment"],
            },
            thinkingConfig=ThinkingConfig(includeThoughts=True, thinkingLevel="LOW"),
        ),
    )


if __name__ == "__main__":
    req = build_request()
    print(json.dumps(req.model_dump(exclude_none=True), indent=2, ensure_ascii=False))
