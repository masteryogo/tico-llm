"""Exemplo Python tipado: construcao e validacao offline de payloads Anthropic Messages."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from schemas.derived.anthropic.models import (  # noqa: E402
    AnthropicMessageParam,
    CreateMessageRequest,
    ThinkingAdaptive,
)


def build_request() -> CreateMessageRequest:
    return CreateMessageRequest(
        model="claude-sonnet-4-5",
        max_tokens=2048,
        system="Seja objetivo e preciso.",
        thinking=ThinkingAdaptive(type="adaptive", display="summarized"),
        output_config={"effort": "medium"},
        messages=[
            AnthropicMessageParam(role="user", content="Resuma o ciclo de vida SSE da Messages API.")
        ],
    )


if __name__ == "__main__":
    req = build_request()
    print(json.dumps(req.model_dump(exclude_none=True), indent=2, ensure_ascii=False))
