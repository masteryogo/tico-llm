"""Integration test: the server-side tool loop on /v1/chat/completions."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tico_llm.core.config import TicoSettings
from tico_llm.core.hardware import detect_hardware
from tico_llm.core.local_runtime import RuntimeStatus
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.router import HybridRouter
from tico_llm.core.server import create_app
from tico_llm.core.storage import PocketStorage


class ScriptedRuntime:
    """A local runtime that emits a tool call first, then a text answer."""

    embed_running = False

    def __init__(self, settings: TicoSettings) -> None:
        self.settings = settings
        self.is_ready = True
        self.download_progress = None
        self.active_model_id = "qwen2.5-3b-q4"
        self._turn = 0
        #: Every payload the loop sent, so tests can inspect the injected system turn.
        self.seen: list[dict[str, Any]] = []

    def status(self) -> RuntimeStatus:
        return RuntimeStatus(state="ready", model_id=self.active_model_id)

    async def start(self, model_id: str | None = None, auto_download: bool = True) -> RuntimeStatus:
        return self.status()

    async def stop(self) -> None:
        self.is_ready = False

    async def embed(self, texts: list[str]) -> None:
        return None

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.seen.append(payload)
        self._turn += 1
        has_tool_msg = any(m.get("role") == "tool" for m in payload["messages"])
        if self._turn == 1 and not has_tool_msg:
            return {
                "id": "chatcmpl-1",
                "model": self.active_model_id,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "tico-search_docs",
                                        "arguments": json.dumps({"query": "list.sort"}),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            }
        return {
            "id": "chatcmpl-2",
            "model": self.active_model_id,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "resposta final"},
                    "finish_reason": "stop",
                }
            ],
        }

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        yield "data: [DONE]\n\n"


def _app(tmp_path: Path, **overrides: Any) -> Any:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="local", **overrides)
    settings.ensure_dirs()
    runtime = ScriptedRuntime(settings)
    router = HybridRouter(settings, runtime, cloud_providers=[])  # type: ignore[arg-type]
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage, runtime)  # type: ignore[arg-type]
    return create_app(
        settings=settings,
        hardware=detect_hardware(),
        local_runtime=runtime,  # type: ignore[arg-type]
        router=router,
        storage=storage,
        rag=rag,
    )


def _client(tmp_path: Path, **overrides: Any) -> TestClient:
    return TestClient(_app(tmp_path, **overrides))


def test_tool_loop_runs_and_reports_steps(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=True) as client:
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": "como ordenar?"}],
                "use_tools": True,
                "stream": False,
            },
        )
    assert resp.status_code == 200
    assert resp.headers.get("X-Tico-Tools") == "true"
    body = resp.json()
    assert body["choices"][0]["message"]["content"] == "resposta final"
    steps = body["tico_tool_steps"]
    assert len(steps) == 1
    assert steps[0]["tool"] == "tico-search_docs"
    assert steps[0]["access"] == "read"
    assert steps[0]["permission"] == "allow"
    assert steps[0]["executed"] is True


def test_declared_language_reaches_the_model(tmp_path: Path) -> None:
    """The client declares its UI locale; the loop turns it into a hard directive."""
    app = _app(tmp_path, tools_enabled=True)
    runtime = app.state.ctx.local_runtime
    with TestClient(app) as client:
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": "leia o LICENSE"}],
                "use_tools": True,
                "stream": False,
                "language": "pt-BR",
            },
        )
    assert resp.status_code == 200
    systems = [m for p in runtime.seen for m in p["messages"] if m.get("role") == "system"]
    assert systems, "the loop should inject a system turn"
    assert "Responda sempre em português." in systems[0]["content"]
    # The hint steers the prompt only -- it must not leak into the model payload.
    assert all("language" not in payload for payload in runtime.seen)


def test_tools_disabled_falls_through_to_single_completion(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=False) as client:
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": "oi"}],
                "use_tools": True,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert "tico_tool_steps" not in body


def test_tool_loop_streams_step_then_answer(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=True) as client:
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": "como ordenar?"}],
                "use_tools": True,
                "stream": True,
            },
        )
    assert resp.status_code == 200
    assert resp.headers.get("X-Tico-Tools") == "true"
    payloads = [
        json.loads(line[len("data: ") :])
        for line in resp.text.splitlines()
        if line.startswith("data: ") and line.strip() != "data: [DONE]"
    ]
    # First a tool step, then the final answer chunk.
    assert any("tico_tool_step" in p for p in payloads)
    step = next(p["tico_tool_step"] for p in payloads if "tico_tool_step" in p)
    assert step["tool"] == "tico-search_docs"
    final = next(p for p in payloads if p.get("choices"))
    assert final["choices"][0]["delta"]["content"] == "resposta final"
    assert resp.text.strip().endswith("data: [DONE]")


async def test_interactive_approval_roundtrip(tmp_path: Path) -> None:
    # Drive the interactive stream in-process (no ASGITransport concurrency):
    # read the SSE chunks, and resolve the pending approval future directly,
    # exactly as POST /v1/tool_approvals/{id} would.
    from tico_llm.core.server import _ensure_tool_registry, _stream_tool_loop_interactive

    # Force the read tool to "ask" so interactive approval kicks in.
    app = _app(tmp_path, tools_enabled=True, tool_overrides={"tico-search_docs": "ask"})
    ctx = app.state.ctx
    registry = await _ensure_tool_registry(ctx)

    response = _stream_tool_loop_interactive(
        ctx,
        registry,
        {"model": "local"},
        [{"role": "user", "content": "q"}],
        "local",
        [],
        None,
        approval_timeout=5.0,
    )

    approval_seen = False
    got_final = False
    async for chunk in response.body_iterator:
        line = chunk.strip()
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        payload = json.loads(line[len("data: ") :])
        if "tico_tool_approval" in payload:
            approval_seen = True
            approval_id = payload["tico_tool_approval"]["id"]
            assert payload["tico_tool_approval"]["tool"] == "tico-search_docs"
            # Resolve exactly as the approval endpoint would.
            ctx.pending_approvals[approval_id].set_result(True)
        elif payload.get("choices"):
            assert payload["choices"][0]["delta"]["content"] == "resposta final"
            got_final = True

    assert approval_seen is True
    assert got_final is True


def test_config_api_sets_tools(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.patch(
            "/api/config",
            json={
                "tools_enabled": True,
                "mcp_servers": [
                    {
                        "name": "fs",
                        "command": "npx",
                        "args": ["-y", "server-filesystem", "."],
                        "env": {"SECRET": "x"},
                    }
                ],
                "tool_overrides": {"fs-write_file": "allow"},
                "tool_max_iterations": 9,
            },
        )
    assert resp.status_code == 200
    public = resp.json()
    assert public["tools_enabled"] is True
    assert public["tool_max_iterations"] == 9
    assert public["mcp_servers"][0]["name"] == "fs"
    # Secret env value is masked in the public view.
    assert "x" not in str(public["mcp_servers"][0].get("env_keys"))
    assert public["mcp_servers"][0]["env_keys"] == ["SECRET"]


def test_tools_listing_is_empty_while_tools_are_off(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/api/tools")
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "tools": [], "errors": {}, "overrides": {}}


def test_tools_listing_names_native_tools_when_enabled(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=True) as client:
        resp = client.get("/api/tools")
    assert resp.status_code == 200
    body = resp.json()
    assert body["enabled"] is True
    by_name = {t["name"]: t for t in body["tools"]}
    assert {"tico-rag_search", "tico-search_docs"} <= set(by_name)
    assert by_name["tico-search_docs"]["provider"] == "tico"
    assert by_name["tico-search_docs"]["raw_name"] == "search_docs"
    assert by_name["tico-search_docs"]["description"]


def test_tools_listing_reports_effective_permission(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=True) as client:
        before = {t["name"]: t for t in client.get("/api/tools").json()["tools"]}
        assert before["tico-search_docs"]["access"] == "read"
        assert before["tico-search_docs"]["permission"] == "allow"
        assert before["tico-search_docs"]["overridden"] is False

        # The app persists the toggle too, so a real PATCH keeps tools on.
        client.patch(
            "/api/config",
            json={"tools_enabled": True, "tool_overrides": {"tico-search_docs": "deny"}},
        )
        after = client.get("/api/tools").json()
    by_name = {t["name"]: t for t in after["tools"]}
    assert by_name["tico-search_docs"]["permission"] == "deny"
    assert by_name["tico-search_docs"]["overridden"] is True
    assert by_name["tico-rag_search"]["overridden"] is False
    assert after["overrides"] == {"tico-search_docs": "deny"}


def test_unknown_approval_id_is_404(tmp_path: Path) -> None:
    with _client(tmp_path, tools_enabled=True) as client:
        resp = client.post("/v1/tool_approvals/does-not-exist", json={"approved": True})
    assert resp.status_code == 404


def test_policy_denies_tool_when_overridden(tmp_path: Path) -> None:
    with _client(
        tmp_path,
        tools_enabled=True,
        tool_overrides={"tico-search_docs": "deny"},
    ) as client:
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": "q"}],
                "use_tools": True,
            },
        )
    body = resp.json()
    step = body["tico_tool_steps"][0]
    assert step["executed"] is False
    assert step["permission"] == "deny"
