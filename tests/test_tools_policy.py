"""Tests for the tool permission engine — the security-critical gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tico_llm.tools.base import ToolSpec
from tico_llm.tools.policy import AuditLogger, ToolPolicy, classify, parse_fs_roots


def _spec(raw_name: str, provider: str = "p") -> ToolSpec:
    from tico_llm.tools.base import namespaced

    return ToolSpec(
        name=namespaced(provider, raw_name), provider=provider, raw_name=raw_name
    )


@pytest.mark.parametrize(
    "raw_name, expected",
    [
        ("read_file", "read"),
        ("list_directory", "read"),
        ("search_docs", "read"),
        ("write_file", "write"),
        ("delete_document", "write"),
        ("git_commit", "write"),
        ("run_command", "exec"),
        ("execute_shell", "exec"),
        ("frobnicate", "exec"),  # unknown -> most restrictive
    ],
)
def test_classify(raw_name: str, expected: str) -> None:
    assert classify(_spec(raw_name)) == expected


def test_read_is_allowed_everywhere() -> None:
    pol = ToolPolicy()
    for interactive in (True, False):
        d = pol.decide(_spec("read_file"), {"path": "x"}, interactive=interactive)
        assert d.permission == "allow"
        assert d.access == "read"


def test_write_asks_with_human_denies_headless() -> None:
    pol = ToolPolicy()
    spec = _spec("write_file")
    assert pol.decide(spec, {}, interactive=True).permission == "ask"
    headless = pol.decide(spec, {}, interactive=False)
    assert headless.permission == "deny"
    assert "pre-authorise" in headless.reason


def test_preauthorisation_lets_headless_write_run() -> None:
    spec = _spec("write_file", provider="filesystem")
    pol = ToolPolicy(overrides={spec.name: "allow"})
    assert pol.decide(spec, {}, interactive=False).permission == "allow"


def test_override_can_deny_a_read() -> None:
    spec = _spec("read_file", provider="filesystem")
    pol = ToolPolicy(overrides={spec.name: "deny"})
    assert pol.decide(spec, {}, interactive=True).permission == "deny"


def test_glob_pattern_override() -> None:
    pol = ToolPolicy(overrides={"filesystem-*": "deny"})
    spec = _spec("read_file", provider="filesystem")
    assert pol.decide(spec, {}, interactive=True).permission == "deny"


def test_exact_override_wins_over_pattern() -> None:
    spec = _spec("read_file", provider="filesystem")
    pol = ToolPolicy(overrides={"filesystem-*": "deny", spec.name: "allow"})
    assert pol.decide(spec, {}, interactive=False).permission == "allow"


def test_path_confinement_denies_outside_root(tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    pol = ToolPolicy(fs_roots=[root])
    # A read inside the root is fine.
    inside = pol.decide(_spec("read_file"), {"path": str(root / "a.txt")}, interactive=True)
    assert inside.permission == "allow"
    # A read outside the root is denied despite read being otherwise free.
    outside = pol.decide(
        _spec("read_file"), {"path": str(tmp_path / "secret.txt")}, interactive=True
    )
    assert outside.permission == "deny"
    assert "outside the allowed roots" in outside.reason


def test_no_roots_means_no_path_check() -> None:
    pol = ToolPolicy()
    d = pol.decide(_spec("read_file"), {"path": "/anywhere/at/all"}, interactive=True)
    assert d.permission == "allow"


def test_from_settings_reads_overrides_and_roots(tmp_path: Path) -> None:
    class S:
        tool_overrides = {"filesystem-write_file": "allow"}
        tool_fs_roots = str(tmp_path)

    pol = ToolPolicy.from_settings(S())
    assert pol.overrides == {"filesystem-write_file": "allow"}
    assert pol.fs_roots == [tmp_path.resolve()]


def test_parse_fs_roots_empty() -> None:
    assert parse_fs_roots(None) == []
    assert parse_fs_roots("  ") == []


def test_audit_logger_writes_jsonl_without_arg_values(tmp_path: Path) -> None:
    log = AuditLogger(tmp_path / "audit.log")
    spec = _spec("write_file", provider="filesystem")
    pol = ToolPolicy()
    decision = pol.decide(spec, {"path": "/etc/passwd"}, interactive=False)
    log.record(spec, decision, executed=False, arguments={"path": "/etc/passwd"})

    lines = (tmp_path / "audit.log").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["tool"] == spec.name
    assert entry["permission"] == "deny"
    assert entry["executed"] is False
    assert entry["arg_keys"] == ["path"]
    # The value of the path argument must not be logged.
    assert "/etc/passwd" not in lines[0]
