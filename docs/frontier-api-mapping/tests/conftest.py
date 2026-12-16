"""Helpers compartilhados para validacao offline de schemas, fixtures e SSE."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

MAPPING_ROOT = Path(__file__).resolve().parents[1]
SCHEMAS_DERIVED = MAPPING_ROOT / "schemas" / "derived"
SCHEMAS_OFFICIAL = MAPPING_ROOT / "schemas" / "official"
FIXTURES_DIR = MAPPING_ROOT / "fixtures"
EXAMPLES_DIR = MAPPING_ROOT / "examples"


@dataclass
class SSEEvent:
    event: str | None
    data: str
    event_id: str | None = None

    def json(self) -> dict[str, Any]:
        return json.loads(self.data)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_validator(relative_schema_path: str) -> Draft202012Validator:
    schema = load_json(SCHEMAS_DERIVED / relative_schema_path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def parse_sse_file(path: Path) -> list[SSEEvent]:
    """Parser SSE conforme especificacao WHATWG (suporta event, data, id e comentarios :...)."""
    events: list[SSEEvent] = []
    cur_event: str | None = None
    cur_id: str | None = None
    cur_data: list[str] = []

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip("\r\n")
        if line == "":
            if cur_data:
                events.append(SSEEvent(event=cur_event, data="\n".join(cur_data), event_id=cur_id))
            cur_event = None
            cur_id = None
            cur_data = []
            continue
        if line.startswith(":"):
            continue
        if ":" in line:
            field, value = line.split(":", 1)
            value = value.lstrip(" ")
        else:
            field, value = line, ""
        if field == "event":
            cur_event = value
        elif field == "data":
            cur_data.append(value)
        elif field == "id":
            cur_id = value

    if cur_data:
        events.append(SSEEvent(event=cur_event, data="\n".join(cur_data), event_id=cur_id))
    return events
