"""Headless Textual pilot tests for the Claude Code x OpenCode hybrid TUI."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from textual.containers import VerticalScroll
from textual.widgets import OptionList, Static

from tico_llm.cli.i18n import t
from tico_llm.cli.tui_app import (
    AssistantTurnWidget,
    ComposerInput,
    TicoTuiApp,
    UserTurnWidget,
)
from tico_llm.cli.tui_completer import (
    WorkspaceFileScanner,
    apply_completion,
    detect_active_trigger,
    resolve_at_mentions,
    suggest_completions,
)
from tico_llm.cli.tui_modals import ModelPickerModal
from tico_llm.core.config import TicoSettings
from tico_llm.core.hardware import detect_hardware
from tico_llm.core.local_runtime import RuntimeStatus
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.router import HybridRouter
from tico_llm.core.server import create_app
from tico_llm.core.storage import PocketStorage


class FakeTuiRuntime:
    def __init__(self, settings: TicoSettings, slow: bool = False) -> None:
        self.settings = settings
        self.is_ready = True
        #: Mirrors LocalLlamaRuntime: the router reads it before taking the
        #: runtime lock, because start() holds that lock for a whole download.
        self.download_progress = None
        self.active_model_id = "qwen2.5-3b-q4"
        self.slow = slow
        self.received_messages: list[list[dict[str, Any]]] = []

    def status(self) -> RuntimeStatus:
        return RuntimeStatus(state="ready", model_id=self.active_model_id, rss_mb=2140.0)

    async def start(self, model_id: str | None = None, auto_download: bool = True) -> RuntimeStatus:
        self.is_ready = True
        if model_id:
            self.active_model_id = model_id
        return self.status()

    async def stop(self) -> None:
        self.is_ready = False

    async def embed(self, texts: list[str]) -> None:
        return None

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.received_messages.append(payload["messages"])
        return {
            "id": "tui-1",
            "object": "chat.completion",
            "model": self.active_model_id,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}}],
        }

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        self.received_messages.append(payload["messages"])
        yield 'data: {"choices":[{"delta":{"content":"Resposta **Markdown** "}}]}\n\n'
        if self.slow:
            await asyncio.sleep(3.0)
        yield 'data: {"choices":[{"delta":{"content":"do motor local."}}]}\n\n'
        yield "data: [DONE]\n\n"


def _make_asgi_client(
    tmp_path: Path, slow: bool = False
) -> tuple[httpx.AsyncClient, FakeTuiRuntime]:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="local")
    settings.ensure_dirs()
    hw = detect_hardware()
    runtime = FakeTuiRuntime(settings, slow=slow)
    router = HybridRouter(settings, runtime, cloud_providers=[])  # type: ignore[arg-type]
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage, runtime)  # type: ignore[arg-type]
    fastapi_app = create_app(
        settings=settings,
        hardware=hw,
        local_runtime=runtime,  # type: ignore[arg-type]
        router=router,
        storage=storage,
        rag=rag,
    )
    transport = httpx.ASGITransport(app=fastapi_app)
    client = httpx.AsyncClient(transport=transport, base_url="http://testdaemon")
    return client, runtime


def test_completer_slash_and_at_file_mentions(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    target_file = tmp_path / "src" / "router_helper.py"
    target_file.write_text("def route():\n    return 'local'\n", encoding="utf-8")

    scanner = WorkspaceFileScanner(tmp_path)

    # Slash trigger
    trig_slash = detect_active_trigger("/mo", 3)
    assert trig_slash is not None and trig_slash.kind == "slash"
    slash_items = suggest_completions(trig_slash, scanner)
    values = [c.value for c in slash_items]
    assert "/model" in values and "/mode" in values

    # `@file` trigger mid-sentence
    prompt = "Explique a funcao em @rout"
    trig_file = detect_active_trigger(prompt, len(prompt))
    assert trig_file is not None and trig_file.kind == "file"
    file_items = suggest_completions(trig_file, scanner)
    assert len(file_items) == 1
    assert file_items[0].value == "@src/router_helper.py "

    completed_text, cursor = apply_completion(prompt, trig_file, file_items[0].value)
    assert completed_text == "Explique a funcao em @src/router_helper.py "
    assert cursor == len(completed_text)

    # Resolve `@file` content injection
    resolved = resolve_at_mentions(completed_text + "por favor", root=tmp_path)
    assert len(resolved.attachments) == 1
    assert resolved.attachments[0].rel_path == "src/router_helper.py"
    assert resolved.attachments[0].line_count == 2
    assert '<arquivo path="src/router_helper.py"' in resolved.llm_text
    assert "def route():" in resolved.llm_text


@pytest.mark.asyncio
async def test_tui_shortcuts_tab_mode_ctrl_b_sidebar_and_ctrl_m_modal(tmp_path: Path) -> None:
    client, _ = _make_asgi_client(tmp_path)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(110, 34)) as pilot:
            await pilot.pause()

            # Sidebar starts hidden (Claude Code clean canvas), Ctrl+B toggles it open
            sidebar = app.query_one("#sidebar", VerticalScroll)
            assert not sidebar.has_class("visible")
            await pilot.press("ctrl+b")
            await pilot.pause()
            assert sidebar.has_class("visible")

            # Tab cycles mode: local -> auto -> cloud_free
            assert app.routing_mode == "local"
            await pilot.press("tab")
            await pilot.pause()
            assert app.routing_mode == "auto"
            await pilot.press("tab")
            await pilot.pause()
            assert app.routing_mode == "cloud_free"

            # Ctrl+M opens visual ModelPickerModal, Escape dismisses cleanly
            await pilot.press("ctrl+m")
            await pilot.pause()
            assert isinstance(app.screen, ModelPickerModal)
            await pilot.press("escape")
            await pilot.pause()
            assert not isinstance(app.screen, ModelPickerModal)
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_tui_slash_popup_lists_all_commands(tmp_path: Path) -> None:
    client, _ = _make_asgi_client(tmp_path)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(110, 34)) as pilot:
            await pilot.pause()
            popup = app.query_one("#completion-popup", OptionList)

            await pilot.press("/")
            await pilot.pause()
            assert popup.has_class("visible")
            assert popup.option_count >= 12
            popup.highlighted = popup.option_count - 1
            await pilot.pause()
            labels = [str(opt.prompt) for opt in popup.options]
            assert any("/sair" in s for s in labels)
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_tui_sidebar_scrollable_in_compact_terminal(tmp_path: Path) -> None:
    client, _ = _make_asgi_client(tmp_path)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(110, 30)) as pilot:
            await pilot.pause()
            await pilot.press("ctrl+b")
            await pilot.pause()
            sidebar = app.query_one("#sidebar", VerticalScroll)
            assert sidebar.has_class("visible")
            assert getattr(sidebar, "allow_vertical_scroll", True) is True
            assert sidebar.max_scroll_y >= 0
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_tui_click_transcript_and_frame_focus_input(tmp_path: Path) -> None:
    client, _ = _make_asgi_client(tmp_path)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(110, 34)) as pilot:
            await pilot.pause()
            composer = app.query_one("#composer-input", ComposerInput)

            await pilot.click("#transcript")
            await pilot.pause()
            assert app.focused is composer

            composer.blur()
            await pilot.pause()
            await pilot.click("#composer-frame")
            await pilot.pause()
            assert app.focused is composer
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_tui_floating_popups_and_streaming_turn_with_at_file(tmp_path: Path) -> None:
    sample = tmp_path / "notas.md"
    sample.write_text("# Arquitetura\nKV cache em Q8_0 evita swap.", encoding="utf-8")

    client, runtime = _make_asgi_client(tmp_path)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(110, 34)) as pilot:
            await pilot.pause()
            composer = app.query_one("#composer-input", ComposerInput)
            popup = app.query_one("#completion-popup", OptionList)

            # Typing `/mo` opens the floating slash popup; Tab autocompletes
            await pilot.press("/", "m", "o")
            await pilot.pause()
            assert popup.has_class("visible")
            assert composer.popup_open is True
            await pilot.press("tab")
            await pilot.pause()
            assert not popup.has_class("visible")
            assert composer.text.startswith("/mo")

            # Clear composer and test `@file` completion + full streaming submission
            composer.set_text_and_cursor("", 0)
            await pilot.pause()

            for ch in "Resuma @not":
                await pilot.press(ch)
            await pilot.pause()
            assert popup.has_class("visible")
            await pilot.press("enter")  # accepts `@notas.md `
            await pilot.pause()
            assert "@notas.md " in composer.text
            assert not popup.has_class("visible")

            # Press Enter to submit turn!
            await pilot.press("enter")
            for _ in range(15):
                await pilot.pause(0.05)
                if not app.is_streaming and app.query(AssistantTurnWidget):
                    break

            user_turns = list(app.query(UserTurnWidget))
            assistant_turns = list(app.query(AssistantTurnWidget))
            assert len(user_turns) == 1
            assert len(assistant_turns) == 1
            assert user_turns[0].attachments[0].rel_path == "notas.md"

            # Verify the attached file content actually reached the LLM backend
            assert len(runtime.received_messages) == 1
            sent_content = runtime.received_messages[0][-1]["content"]
            assert '<arquivo path="notas.md"' in sent_content
            assert "KV cache em Q8_0" in sent_content

            # Verify Claude Code `⎿` telemetry footer rendered
            meta_render = str(assistant_turns[0].meta_widget.render())
            assert "local" in meta_render and "qwen2.5-3b-q4" in meta_render
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_tui_escape_interrupts_inflight_stream(tmp_path: Path) -> None:
    client, _ = _make_asgi_client(tmp_path, slow=True)
    app = TicoTuiApp(
        daemon_url="http://testdaemon",
        initial_mode="local",
        workspace_root=tmp_path,
        http_client=client,
    )
    try:
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            for ch in "Oi":
                await pilot.press(ch)
            await pilot.press("enter")
            await pilot.pause(0.15)
            assert app.is_streaming is True

            # Press Escape to cancel active generation
            await pilot.press("escape")
            for _ in range(20):
                await pilot.pause(0.05)
                if not app.is_streaming:
                    break

            assert app.is_streaming is False
            turn = app.query_one(AssistantTurnWidget)
            meta_txt = str(turn.query_one(".assistant-meta", Static).render())
            assert t("chat.interrupted") in meta_txt  # locale-independent
    finally:
        await client.aclose()
