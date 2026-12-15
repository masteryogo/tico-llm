"""The stale-daemon guard: detection, replacement, and what must never be killed.

The bug these cover is silent by nature -- an older daemon answers, a newer
client attaches, and settings vanish without an error -- so the tests assert
on the *absence* of silence as much as on the takeover itself.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tico_llm.core import takeover as takeover_mod
from tico_llm.core.config import TicoSettings
from tico_llm.core.daemon_record import (
    read_record,
    record_path,
    terminate_recorded,
    write_record,
)
from tico_llm.core.hardware import detect_hardware
from tico_llm.core.local_runtime import RuntimeStatus
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.router import HybridRouter
from tico_llm.core.server import API_VERSION, create_app
from tico_llm.core.storage import PocketStorage
from tico_llm.core.takeover import LEGACY_API_VERSION, Probe, claim_port


class StubRuntime:
    embed_running = False

    def __init__(self, settings: TicoSettings) -> None:
        self.settings = settings
        self.is_ready = True
        self.download_progress = None
        self.active_model_id = "qwen2.5-3b-q4"

    def status(self) -> RuntimeStatus:
        return RuntimeStatus(state="ready", model_id=self.active_model_id)

    async def start(self, model_id: str | None = None, auto_download: bool = True) -> RuntimeStatus:
        return self.status()

    async def stop(self) -> None:
        self.is_ready = False

    async def embed(self, texts: list[str]) -> None:
        return None


def _client(tmp_path: Path) -> TestClient:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="local")
    settings.ensure_dirs()
    runtime = StubRuntime(settings)
    storage = PocketStorage(settings.db_path)
    app = create_app(
        settings=settings,
        hardware=detect_hardware(),
        local_runtime=runtime,  # type: ignore[arg-type]
        router=HybridRouter(settings, runtime, cloud_providers=[]),  # type: ignore[arg-type]
        storage=storage,
        rag=LocalRAGEngine(storage, runtime),  # type: ignore[arg-type]
    )
    # The shutdown guard checks the caller's address, and TestClient's default
    # ("testclient") is not one. Presenting a loopback peer keeps the guard
    # under test instead of quietly tripping on the harness.
    return TestClient(app, client=("127.0.0.1", 54321))


# --- The contract a client reads -----------------------------------------


def test_health_declares_the_api_contract(tmp_path: Path) -> None:
    """Without this field a client cannot tell a current daemon from a stale one."""
    with _client(tmp_path) as client:
        body = client.get("/health").json()
    assert body["api_version"] == API_VERSION
    assert isinstance(body["pid"], int)


def test_unknown_config_key_is_rejected_not_dropped(tmp_path: Path) -> None:
    """The original bug: an unknown field accepted with 200 and silently lost."""
    with _client(tmp_path) as client:
        resp = client.patch("/api/config", json={"field_from_a_newer_build": True})
    assert resp.status_code == 422


def test_roots_may_be_sent_as_a_list(tmp_path: Path) -> None:
    """The front end sends paths; joining them is the daemon's job."""
    with _client(tmp_path) as client:
        resp = client.patch(
            "/api/config",
            json={"tool_fs_roots": [str(tmp_path / "a"), str(tmp_path / "b")]},
        )
    assert resp.status_code == 200
    assert len(resp.json()["tool_fs_roots_list"]) == 2


def test_known_config_key_still_persists(tmp_path: Path) -> None:
    """Forbidding extras must not break the fields that do exist."""
    with _client(tmp_path) as client:
        resp = client.patch("/api/config", json={"tools_enabled": True})
    assert resp.status_code == 200
    assert resp.json()["tools_enabled"] is True


# --- Shutdown, and who may ask for it -------------------------------------


def test_shutdown_refuses_a_foreign_origin(tmp_path: Path) -> None:
    """A simple POST skips CORS preflight, so the handler must check Origin itself."""
    with _client(tmp_path) as client:
        client.app.state.request_shutdown = lambda: None  # type: ignore[attr-defined]
        resp = client.post("/api/shutdown", headers={"Origin": "https://evil.example"})
    assert resp.status_code == 403


def test_shutdown_accepts_our_own_front_end(tmp_path: Path) -> None:
    called: list[bool] = []
    with _client(tmp_path) as client:
        client.app.state.request_shutdown = lambda: called.append(True)  # type: ignore[attr-defined]
        resp = client.post("/api/shutdown", headers={"Origin": "http://localhost:1420"})
    assert resp.status_code == 200
    assert called == [True]


def test_shutdown_reports_when_it_cannot_stop(tmp_path: Path) -> None:
    """Better a 501 than a 200 that promises a shutdown which never happens."""
    with _client(tmp_path) as client:
        resp = client.post("/api/shutdown")
    assert resp.status_code == 501


# --- Claiming the port ----------------------------------------------------


def _settings(tmp_path: Path) -> TicoSettings:
    s = TicoSettings(data_dir=tmp_path)
    s.ensure_dirs()
    return s


def test_free_port_is_claimed_without_touching_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover_mod, "probe_port", lambda *a, **k: Probe(kind="free"))
    result = claim_port(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "free"


def test_a_daemon_on_our_own_contract_is_left_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same contract means no reason to disturb it -- other clients may be mid-turn."""
    monkeypatch.setattr(
        takeover_mod,
        "probe_port",
        lambda *a, **k: Probe(kind="tico", api_version=API_VERSION, pid=4321),
    )
    killed: list[Any] = []
    monkeypatch.setattr(takeover_mod, "terminate_recorded", lambda *a, **k: killed.append(a))
    result = claim_port(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "occupied_same"
    assert killed == []


def test_a_stranger_on_the_port_is_never_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Port 8000 is shared with half the ecosystem; unidentified means untouched."""
    monkeypatch.setattr(takeover_mod, "probe_port", lambda *a, **k: Probe(kind="foreign"))
    killed: list[Any] = []
    monkeypatch.setattr(takeover_mod, "terminate_recorded", lambda *a, **k: killed.append(a))
    result = claim_port(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "occupied_foreign"
    assert killed == []


def test_a_stale_daemon_is_asked_to_stop_and_the_port_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        takeover_mod,
        "probe_port",
        lambda *a, **k: Probe(kind="tico", api_version=LEGACY_API_VERSION, pid=99),
    )
    asked: list[str] = []
    monkeypatch.setattr(
        takeover_mod.httpx, "post", lambda url, **k: asked.append(url) or None
    )
    monkeypatch.setattr(takeover_mod, "_wait_for_release", lambda *a, **k: True)
    result = claim_port(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "taken"
    assert result.stopped_pid == 99
    assert asked and asked[0].endswith("/api/shutdown")


def test_a_stale_daemon_that_will_not_go_is_reported_not_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one outcome that must never fall through to 'attach anyway'."""
    monkeypatch.setattr(
        takeover_mod,
        "probe_port",
        lambda *a, **k: Probe(kind="tico", api_version=LEGACY_API_VERSION, pid=99),
    )
    monkeypatch.setattr(takeover_mod.httpx, "post", lambda url, **k: None)
    monkeypatch.setattr(takeover_mod, "_wait_for_release", lambda *a, **k: False)
    monkeypatch.setattr(takeover_mod, "terminate_recorded", lambda *a, **k: None)
    result = claim_port(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "failed"


def test_legacy_daemon_without_the_field_counts_as_stale() -> None:
    """Absence dates the build precisely: before the contract existed."""
    assert Probe(kind="tico", api_version=LEGACY_API_VERSION).is_stale is True
    assert Probe(kind="tico", api_version=API_VERSION).is_stale is False
    assert Probe(kind="foreign").is_stale is False


# --- The record that makes the fallback safe ------------------------------


def test_record_round_trips(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    write_record(settings, port=8000, api_version=API_VERSION)
    record = read_record(settings)
    assert record is not None
    assert record["port"] == 8000
    assert isinstance(record["create_time"], float)


def test_a_recycled_pid_is_not_killed(tmp_path: Path) -> None:
    """A PID outlives its process; without create_time we would kill a stranger."""
    settings = _settings(tmp_path)
    write_record(settings, port=8000, api_version=API_VERSION)
    record = json.loads(record_path(settings).read_text(encoding="utf-8"))
    # Same PID, different process: exactly what PID recycling looks like.
    record["create_time"] = record["create_time"] - 10_000
    record_path(settings).write_text(json.dumps(record), encoding="utf-8")
    assert terminate_recorded(settings) is None


def test_a_corrupt_record_is_treated_as_absent(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record_path(settings).write_text("{not json", encoding="utf-8")
    assert read_record(settings) is None
    assert terminate_recorded(settings) is None


# --- tico stop / stop_daemon ----------------------------------------------


def test_stop_daemon_when_free_reports_not_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover_mod, "probe_port", lambda *a, **k: Probe(kind="free"))
    result = takeover_mod.stop_daemon(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "not_running"


def test_stop_daemon_refuses_foreign_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover_mod, "probe_port", lambda *a, **k: Probe(kind="foreign"))
    killed: list[Any] = []
    monkeypatch.setattr(takeover_mod, "terminate_recorded", lambda *a, **k: killed.append(a))
    result = takeover_mod.stop_daemon(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "foreign"
    assert killed == []


def test_stop_daemon_stops_tico_gracefully(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        takeover_mod,
        "probe_port",
        lambda *a, **k: Probe(kind="tico", api_version=API_VERSION, pid=123),
    )
    asked: list[str] = []
    monkeypatch.setattr(
        takeover_mod.httpx, "post", lambda url, **k: asked.append(url) or None
    )
    monkeypatch.setattr(takeover_mod, "_wait_for_release", lambda *a, **k: True)
    result = takeover_mod.stop_daemon(_settings(tmp_path), "127.0.0.1", 8000)
    assert result.outcome == "stopped"
    assert result.stopped_pid == 123
    assert asked and asked[0].endswith("/api/shutdown")


def test_cli_stop_json_output(monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from tico_llm.cli import main as cli_main

    monkeypatch.setattr(
        cli_main,
        "stop_daemon",
        lambda *a, **k: takeover_mod.StopResult(
            outcome="stopped",
            probe=Probe(kind="tico", api_version=API_VERSION, pid=321),
            stopped_pid=321,
        ),
    )
    res = CliRunner().invoke(cli_main.app, ["stop", "--json"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["outcome"] == "stopped"
    assert payload["stopped_pid"] == 321
