"""Integration tests for FastAPI daemon endpoints and Typer CLI commands."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tico_llm import __version__
from tico_llm.cli.main import app as cli_app
from tico_llm.core.config import TicoSettings
from tico_llm.core.hardware import detect_hardware
from tico_llm.core.local_runtime import RuntimeStatus
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.router import HybridRouter
from tico_llm.core.server import create_app
from tico_llm.core.storage import PocketStorage


class StubLocalRuntime:
    #: Class-level so a test can flip it without rebuilding the stub.
    embed_running = False

    def __init__(self, settings: TicoSettings) -> None:
        self.settings = settings
        self.is_ready = True
        #: Mirrors LocalLlamaRuntime: the router reads it before taking the
        #: runtime lock, because start() holds that lock for a whole download.
        self.download_progress = None
        self.active_model_id = "qwen2.5-3b-q4"

    def status(self) -> RuntimeStatus:
        return RuntimeStatus(state="ready", model_id=self.active_model_id)

    async def start(self, model_id: str | None = None, auto_download: bool = True) -> RuntimeStatus:
        self.is_ready = True
        self.active_model_id = model_id or "qwen2.5-3b-q4"
        return self.status()

    async def stop(self) -> None:
        self.is_ready = False

    async def embed(self, texts: list[str]) -> None:
        return None

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_msg = payload["messages"][-1]["content"]
        return {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "model": self.active_model_id,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": f"Eco local: {last_msg}"},
                    "finish_reason": "stop",
                }
            ],
        }

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        yield 'data: {"choices":[{"delta":{"content":"Oi "}}]}\n\n'
        yield 'data: {"choices":[{"delta":{"content":"streaming!"}}]}\n\n'
        yield "data: [DONE]\n\n"


def _build_test_client(tmp_path: Path) -> TestClient:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="local")
    settings.ensure_dirs()
    hw = detect_hardware()
    runtime = StubLocalRuntime(settings)
    router = HybridRouter(settings, runtime, cloud_providers=[])  # type: ignore[arg-type]
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage, runtime)  # type: ignore[arg-type]
    app = create_app(
        settings=settings,
        hardware=hw,
        local_runtime=runtime,  # type: ignore[arg-type]
        router=router,
        storage=storage,
        rag=rag,
    )
    return TestClient(app)


def test_daemon_health_status_catalog_and_models(tmp_path: Path) -> None:
    with _build_test_client(tmp_path) as client:
        assert client.get("/health").json()["status"] == "ok"
        status = client.get("/api/status").json()
        assert status["hardware"]["ram_total_gb"] > 0
        assert status["recommended"]["model"]["id"]

        cat = client.get("/api/catalog").json()
        assert len(cat["items"]) >= 8

        models = client.get("/v1/models").json()
        assert models["object"] == "list"
        assert any(m["id"] == "auto" for m in models["data"])


def test_daemon_chat_rag_and_streaming_persistence(tmp_path: Path) -> None:
    with _build_test_client(tmp_path) as client:
        # Ingest RAG note
        ingest = client.post(
            "/api/rag/ingest/text",
            json={
                "title": "arquitetura.md",
                "source": "note://arch",
                "text": "O daemon Tico roda na porta 8000 com API compativel com OpenAI.",
            },
        )
        assert ingest.status_code == 200

        # Create conversation
        conv = client.post("/api/conversations", json={"title": "Conversa teste"}).json()
        conv_id = conv["id"]

        # Non-streaming chat with RAG
        resp = client.post(
            "/v1/chat/completions",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "Qual porta o daemon usa?"}],
                "use_rag": True,
                "conversation_id": conv_id,
            },
        )
        assert resp.status_code == 200
        assert resp.headers["X-Tico-Provider"] == "local"
        data = resp.json()
        assert data["tico"]["provider"] == "local"
        assert len(data["rag_sources"]) == 1

        # Streaming chat also persists messages
        with client.stream(
            "POST",
            "/v1/chat/completions",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "Teste stream"}],
                "stream": True,
                "conversation_id": conv_id,
            },
        ) as sresp:
            assert sresp.status_code == 200
            assert sresp.headers["X-Tico-Provider"] == "local"
            body_text = "".join(sresp.iter_text())
            assert "streaming!" in body_text
            assert '"tico"' in body_text

        msgs = client.get(f"/api/conversations/{conv_id}/messages").json()
        assert len(msgs) == 4
        assert msgs[-1]["content"] == "Oi streaming!"


def test_daemon_config_masks_keys(tmp_path: Path) -> None:
    with _build_test_client(tmp_path) as client:
        patched = client.patch(
            "/api/config",
            json={"routing_mode": "auto", "groq_api_key": "gsk_secret_123"},
        ).json()
        assert patched["routing_mode"] == "auto"
        assert patched["groq_configured"] is True
        assert "gsk_secret_123" not in str(patched)


def test_cli_doctor_catalog_and_rag_commands(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TICO_DATA_DIR", str(tmp_path))
    runner = CliRunner()

    res_ver = runner.invoke(cli_app, ["version"])
    assert res_ver.exit_code == 0
    # Compared against the installed metadata, not a literal: a literal here
    # has to be edited on every release, which tests the edit, not the command.
    assert __version__ in res_ver.stdout

    res_doc = runner.invoke(cli_app, ["doctor"])
    assert res_doc.exit_code == 0
    assert "Hardware" in res_doc.stdout

    res_cat = runner.invoke(cli_app, ["catalog"])
    assert res_cat.exit_code == 0
    assert "qwen2.5" in res_cat.stdout

    sample = tmp_path / "nota.txt"
    sample.write_text("Tico usa SQLite FTS5 para busca BM25 offline.", encoding="utf-8")
    res_add = runner.invoke(cli_app, ["rag", "add", str(sample)])
    assert res_add.exit_code == 0

    res_search = runner.invoke(cli_app, ["rag", "search", "BM25"])
    assert res_search.exit_code == 0
    assert "nota.txt" in res_search.stdout
