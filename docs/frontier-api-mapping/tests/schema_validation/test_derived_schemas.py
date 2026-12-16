"""Testes de integridade dos schemas oficiais, metadados derivados e validacao de fixtures."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from conftest import (
    FIXTURES_DIR,
    SCHEMAS_DERIVED,
    SCHEMAS_OFFICIAL,
    load_json,
    load_validator,
)

REQUIRED_DERIVED_META_KEYS = {
    "laboratory",
    "api",
    "endpoint",
    "version",
    "source",
    "extracted_at",
    "nature",
    "known_limitations",
}


def _collect_fixture_cases() -> list[tuple[str, dict[str, Any]]]:
    cases: list[tuple[str, dict[str, Any]]] = []
    for subdir in ("requests", "responses", "errors", "multimodal"):
        for path in sorted((FIXTURES_DIR / subdir).glob("*.json")):
            data = load_json(path)
            for item in data["fixtures"]:
                cases.append((f"{subdir}:{item['id']}", item))
    return cases


@pytest.mark.parametrize("schema_path", sorted(SCHEMAS_DERIVED.rglob("*.schema.json")))
def test_derived_schema_is_valid_draft_2020_12_and_has_metadata(schema_path: Path) -> None:
    schema = load_json(schema_path)
    Draft202012Validator.check_schema(schema)
    meta = schema.get("x-source-metadata")
    assert isinstance(meta, dict), f"Missing x-source-metadata in {schema_path}"
    assert REQUIRED_DERIVED_META_KEYS.issubset(meta.keys())
    assert meta["nature"] == "derived"


@pytest.mark.parametrize("lab", ["openai", "anthropic", "gemini", "qwen"])
def test_official_manifest_and_preserved_files_exist(lab: str) -> None:
    manifest_path = SCHEMAS_OFFICIAL / lab / "MANIFEST.json"
    assert manifest_path.exists(), f"Missing official MANIFEST.json for {lab}"
    manifest = load_json(manifest_path)
    assert manifest["laboratory"] == lab
    assert manifest["nature"] == "official"
    assert len(manifest["files"]) >= 2
    for entry in manifest["files"]:
        file_path = SCHEMAS_OFFICIAL / lab / entry["path"]
        assert file_path.exists() and file_path.stat().st_size > 0, (
            f"Missing official file: {file_path}"
        )


@pytest.mark.parametrize(("case_id", "case"), _collect_fixture_cases(), ids=lambda x: x if isinstance(x, str) else "")
def test_fixture_conforms_to_declared_schema(case_id: str, case: dict[str, Any]) -> None:
    validator = load_validator(case["schema"])
    errors = list(validator.iter_errors(case["payload"]))
    if case["expected_valid"]:
        assert not errors, f"{case_id} expected valid, got errors: {[e.message for e in errors]}"
    else:
        assert errors, f"{case_id} expected invalid, but passed schema validation"
