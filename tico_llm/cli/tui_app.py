"""Hybrid Claude Code x OpenCode Terminal UI built with Textual."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from pathlib import Path
from typing import Any

import httpx
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widgets import Button, Markdown, OptionList, Static, TextArea
from textual.widgets.option_list import Option
from textual.worker import Worker

from tico_llm import __version__
from tico_llm.cli.i18n import t
from tico_llm.cli.stream_pacing import PacedEmitter
from tico_llm.cli.theme import MASCOT_BOTTOM, MASCOT_POSES, MASCOT_TOP
from tico_llm.cli.tui_completer import (
    AttachedFile,
    CompletionCandidate,
    TriggerMatch,
    WorkspaceFileScanner,
    apply_completion,
    detect_active_trigger,
    resolve_at_mentions,
    suggest_completions,
)
from tico_llm.cli.tui_modals import (
    HelpModal,
    ModelPickerModal,
    ToolApprovalModal,
    build_model_choices,
)
from tico_llm.core.config import RoutingMode
from tico_llm.core.errors import describe
from tico_llm.core.locale import active_locale

MODE_CYCLE: tuple[RoutingMode, ...] = ("local", "auto", "cloud_free")
MODE_BADGES: dict[RoutingMode, tuple[str, str]] = {
    "local": ("● LOCAL", "bold #3fb950"),
    "auto": ("● AUTO", "bold #58a6ff"),
    "cloud_free": ("● CLOUD", "bold #d2a8ff"),
}


def _render_tico(pose: str = "default") -> str:
    eye = MASCOT_POSES.get(pose, MASCOT_POSES["default"])
    return f"{MASCOT_TOP}\n{eye}\n{MASCOT_BOTTOM}"


def _ram_bar(used_gb: float, total_gb: float, width: int = 12) -> str:
    ratio = min(1.0, max(0.0, used_gb / max(0.1, total_gb)))
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


# Alguns terminais no Windows (layout ABNT2 / teclado numerico) reportam estas
# teclas sem `character`, e o TextArea entao nao insere nada. Traduzimos na mao.
_KEYPAD_CHARS = {
    "divide": "/",
    "multiply": "*",
    "subtract": "-",
    "minus": "-",
    "add": "+",
    "plus": "+",
    "decimal": ",",
    "separator": ".",
}


def _estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 4.0)) if text else 0


class ComposerInput(TextArea):
    """Claude Code x OpenCode composer: Enter sends, Shift+Enter newline, Tab mode/complete."""

    class Submitted(Message):
        def __init__(self, text: str) -> None:
            super().__init__()
            self.text = text

    class CycleModeRequested(Message):
        pass

    class PopupNavigate(Message):
        def __init__(self, delta: int) -> None:
            super().__init__()
            self.delta = delta

    class PopupAccept(Message):
        pass

    class PopupDismiss(Message):
        pass

    class HistoryRecall(Message):
        def __init__(self, delta: int) -> None:
            super().__init__()
            self.delta = delta

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            "",
            soft_wrap=True,
            show_line_numbers=False,
            tab_behavior="indent",
            **kwargs,
        )
        self.popup_open: bool = False

    def linear_cursor_offset(self) -> int:
        row, col = self.cursor_location
        lines = self.text.split("\n")
        prefix_len = sum(len(lines[r]) + 1 for r in range(min(row, len(lines))))
        return min(len(self.text), prefix_len + col)

    def set_text_and_cursor(self, new_text: str, offset: int) -> None:
        self.load_text(new_text)
        rem = max(0, min(len(new_text), offset))
        lines = new_text.split("\n")
        for r, line in enumerate(lines):
            if rem <= len(line):
                self.move_cursor((r, rem))
                return
            rem -= len(line) + 1
        self.move_cursor((len(lines) - 1, len(lines[-1])))

    async def _on_key(self, event: events.Key) -> None:
        if self.popup_open:
            if event.key == "down":
                event.prevent_default()
                event.stop()
                self.post_message(self.PopupNavigate(1))
                return
            if event.key == "up":
                event.prevent_default()
                event.stop()
                self.post_message(self.PopupNavigate(-1))
                return
            if event.key in {"tab", "enter"}:
                event.prevent_default()
                event.stop()
                self.post_message(self.PopupAccept())
                return
            if event.key == "escape":
                event.prevent_default()
                event.stop()
                self.post_message(self.PopupDismiss())
                return

        if event.key == "tab":
            event.prevent_default()
            event.stop()
            self.post_message(self.CycleModeRequested())
            return

        if event.key in {"shift+enter", "ctrl+j"}:
            event.prevent_default()
            event.stop()
            self.insert("\n")
            return

        if event.key == "enter":
            event.prevent_default()
            event.stop()
            payload = self.text.strip()
            if payload:
                self.post_message(self.Submitted(payload))
            return

        if event.key == "up" and "\n" not in self.text and not self.text.strip():
            event.prevent_default()
            event.stop()
            self.post_message(self.HistoryRecall(-1))
            return

        if event.key == "down" and "\n" not in self.text and not self.text.strip():
            event.prevent_default()
            event.stop()
            self.post_message(self.HistoryRecall(1))
            return

        if event.character is None and event.key in _KEYPAD_CHARS:
            event.prevent_default()
            event.stop()
            self.insert(_KEYPAD_CHARS[event.key])
            return

        await super()._on_key(event)


class UserTurnWidget(Vertical):
    """OpenCode-inspired user message with left vertical accent bar and `@file` chips."""

    def __init__(self, text: str, attachments: list[AttachedFile] | None = None) -> None:
        super().__init__(classes="turn-user")
        self.user_text = text
        self.attachments = attachments or []

    def compose(self) -> ComposeResult:
        yield Static(Text(self.user_text, style="bold #e6eaf2"))
        if self.attachments:
            chips = "  ".join(
                f"◇ {a.rel_path} ({a.line_count} linhas{' · truncado' if a.truncated else ''})"
                for a in self.attachments
            )
            yield Static(chips, classes="turn-user-files")


class AssistantTurnWidget(Vertical):
    """Claude Code-inspired borderless assistant turn with inline pulse + `⎿` telemetry."""

    def __init__(self, mode: str) -> None:
        super().__init__(classes="turn-assistant")
        self.mode = mode
        self._started = time.perf_counter()
        self._timer: Timer | None = None
        #: provider, model, fallback - kept so the header can be re-rendered
        #: with the pacing indicator without losing what it already showed.
        self._engine: tuple[str, str, bool] = ("tico", "", False)
        self.header_widget = Static("▌ tico", classes="assistant-header")
        self.thinking_widget = Static(
            f"▞ Preparando motor ({mode})... 0.0s  (Esc interrompe)",
            classes="assistant-thinking",
        )
        self.markdown_widget = Markdown("", classes="assistant-body")
        self.meta_widget = Static("", classes="assistant-meta")

    def compose(self) -> ComposeResult:
        yield self.header_widget
        yield self.thinking_widget
        yield self.markdown_widget
        yield self.meta_widget

    def on_mount(self) -> None:
        self.meta_widget.display = False
        self._timer = self.set_interval(0.2, self._tick_thinking)

    def _tick_thinking(self) -> None:
        if self.thinking_widget.display:
            elapsed = time.perf_counter() - self._started
            msg = (
                f"▞ Aquecendo motor ({self.mode}) e aguardando 1º token... "
                f"{elapsed:.1f}s  (Esc interrompe)"
            )
            self.thinking_widget.update(msg)

    def set_engine(self, provider: str, model: str, fallback: bool = False) -> None:
        self._engine = (provider, model, fallback)
        self._render_header()

    def _render_header(self, pacing_frame: str = "") -> None:
        provider, model, fallback = self._engine
        txt = Text("▌ ", style="bold #3fb950" if provider == "local" else "bold #58a6ff")
        # "local" is the wire name for our own engine; the person sees the product.
        shown = "tico" if provider == "local" else provider
        txt.append(shown, style="bold #3fb950" if provider == "local" else "bold #58a6ff")
        if model:
            txt.append(f" · {model}", style="bold #e6eaf2")
        if fallback:
            txt.append("  ⚠ fallback", style="bold #e0a458")
        if pacing_frame:
            # The pacer is holding a block. Without this the interface looks
            # stalled for exactly as long as it is deliberately waiting.
            txt.append(f"  {pacing_frame}", style="#6b7488")
        self.header_widget.update(txt)

    def set_pacing(self, holding: bool, frame: int = 0) -> None:
        """Show that text is being held for the next block, or stop showing it."""
        self._render_header("·" * (1 + frame % 3) if holding else "")

    def mark_first_token(self) -> float:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self.thinking_widget.display = False
        return time.perf_counter() - self._started

    def finish(
        self,
        *,
        provider: str,
        model: str,
        fallback: bool,
        ttft_s: float | None,
        total_text: str,
        rag_sources: list[dict[str, Any]],
        interrupted: bool = False,
        error_msg: str | None = None,
    ) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self.thinking_widget.display = False
        self.set_engine(provider, model, fallback=fallback)

        elapsed = max(0.01, time.perf_counter() - self._started)
        parts: list[str] = [f"{provider} · {model}"]
        if ttft_s is not None:
            parts.append(f"TTFT {ttft_s:.2f}s")
            gen_window = max(0.05, elapsed - ttft_s)
            tok_count = _estimate_tokens(total_text)
            parts.append(f"~{tok_count / gen_window:.1f} tok/s")
        parts.append(f"{elapsed:.1f}s")
        if fallback:
            parts.append("⚠ fallback")
        if interrupted:
            parts.append(f'⚠ {t("chat.interrupted")}')
        if error_msg:
            parts.append(f"✗ {error_msg}")

        footer = f"⎿  {' · '.join(parts)}"
        if rag_sources:
            refs = ", ".join(
                f"{s.get('title', 'doc')} #{int(s.get('chunk_index', 0)) + 1}"
                for s in rag_sources[:4]
            )
            footer += f"\n⎿  fontes RAG: {refs}"

        self.meta_widget.update(footer)
        self.meta_widget.display = True


class TicoTuiApp(App[int]):
    """Hybrid Claude Code x OpenCode interactive TUI for Tico."""

    CSS_PATH = "tui.tcss"
    TITLE = "Tico"

    BINDINGS = [
        Binding("ctrl+m", "open_model_picker", t("tui.bind.models"), priority=True),
        Binding("ctrl+b", "toggle_sidebar", t("tui.bind.panel"), priority=True),
        Binding("ctrl+n", "new_conversation", t("tui.bind.new_chat"), priority=True),
        Binding("ctrl+l", "clear_transcript", t("tui.bind.clear"), priority=True),
        Binding("f1", "open_help", t("tui.bind.help"), priority=True),
        Binding("escape", "cancel_or_dismiss", t("tui.bind.stop"), show=False, priority=True),
        Binding("ctrl+q", "quit_app", t("tui.bind.quit"), priority=True),
    ]

    def __init__(
        self,
        daemon_url: str = "http://127.0.0.1:8000",
        initial_model: str = "auto",
        initial_mode: RoutingMode = "auto",
        use_rag: bool = False,
        workspace_root: Path | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__()
        self.daemon_url = daemon_url.rstrip("/")
        self.current_model = initial_model
        self.routing_mode: RoutingMode = initial_mode
        self.use_rag = use_rag
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.scanner = WorkspaceFileScanner(self.workspace_root)

        self._external_http = http_client is not None
        self._http = http_client or httpx.AsyncClient(
            base_url=self.daemon_url,
            timeout=httpx.Timeout(10.0, read=300.0),
        )

        self.conversation_id: str | None = None
        self.messages_history: list[dict[str, str]] = []
        self.prompt_history: list[str] = []
        self._history_cursor: int = 0

        self._status_cache: dict[str, Any] | None = None
        self._catalog_cache: dict[str, Any] | None = None
        self._conversations_cache: list[dict[str, Any]] = []
        self._docs_cache: list[dict[str, Any]] = []

        self._active_trigger: TriggerMatch | None = None
        self._popup_candidates: list[CompletionCandidate] = []
        self._suppress_completion_once: bool = False

        self._active_stream_worker: Worker[None] | None = None
        self.is_streaming: bool = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="workspace-row"):
            with VerticalScroll(id="sidebar"):
                yield Static(t("tui.sb.hardware"), classes="sb-section-title")
                yield Static(t("tui.sb.loading"), id="sb-hw-card", classes="sb-card")
                yield Button(t("tui.sb.stop_engine"), id="btn-stop-local", classes="sb-btn")

                yield Static(t("tui.sb.rag"), classes="sb-section-title")
                yield Static(t("tui.sb.docs_count"), id="sb-rag-card", classes="sb-card")
                yield Button(t("tui.sb.toggle_rag"), id="btn-toggle-rag", classes="sb-btn")

                yield Static(t("tui.sb.conversations"), classes="sb-section-title")
                yield Button(t("tui.sb.new_conversation"), id="btn-new-conv", classes="sb-btn")
                yield OptionList(id="conv-options")

            with Vertical(id="chat-column"):
                with VerticalScroll(id="transcript"), Vertical(id="hero-card"):
                    with Horizontal(id="hero-top"):
                        yield Static(_render_tico("default"), id="hero-mascot")
                        yield Static(self._build_hero_meta_text(), id="hero-meta")
                    yield Static(
                        t("tui.hero.hints"),
                        id="hero-hints",
                    )

                with Vertical(id="composer-dock"):
                    yield OptionList(id="completion-popup")
                    with Horizontal(id="composer-frame"):
                        yield Static("❯ ", id="composer-caret")
                        yield ComposerInput(id="composer-input")

        with Horizontal(id="status-bar"):
            yield Static("", id="status-left")
            yield Static(
                "Tab modo · Ctrl+M modelos · Ctrl+B painel · F1 ajuda · Esc parar",
                id="status-right",
            )

    async def on_mount(self) -> None:
        self._refresh_status_bar()
        self.query_one("#composer-input", ComposerInput).focus()
        await self._bootstrap_daemon_state()
        self.set_interval(6.0, self._poll_status_background)

    async def on_unmount(self) -> None:
        if not self._external_http:
            with contextlib.suppress(Exception):
                await self._http.aclose()

    def _build_hero_meta_text(self) -> Text:
        txt = Text()
        txt.append(f"Tico v{__version__}\n", style="bold #e6eaf2")
        cwd_short = str(self.workspace_root)
        if len(cwd_short) > 54:
            cwd_short = "..." + cwd_short[-51:]
        txt.append(f"Workspace: {cwd_short}\n", style="#7d879c")

        if self._status_cache:
            hw = self._status_cache.get("hardware") or {}
            rec = ((self._status_cache.get("recommended") or {}).get("model") or {}).get(
                "id", "auto"
            )
            backend = str(hw.get("best_backend", "cpu")).upper()
            ram_safe = float(hw.get("safe_ram_budget_gb", 0.0))
            ram_tot = float(hw.get("ram_total_gb", 0.0))
            txt.append(
                f"Runtime: {backend} · RAM segura {ram_safe:.1f}/{ram_tot:.1f} GB "
                f"· Recomendado: {rec}",
                style="#3fb950",
            )
        else:
            txt.append(f"Daemon: {self.daemon_url}", style="#7d879c")
        return txt

    async def _bootstrap_daemon_state(self) -> None:
        await self._fetch_all_state(sync_mode_from_daemon=True)
        if self.conversation_id is None:
            with contextlib.suppress(Exception):
                resp = await self._http.post("/api/conversations", json={"title": "Sessao TUI"})
                if resp.status_code == 200:
                    self.conversation_id = resp.json().get("id")
                    await self._refresh_conversations_list()

    @work(exclusive=True, group="status_poll")
    async def _poll_status_background(self) -> None:
        await self._fetch_all_state(sync_mode_from_daemon=False)

    async def _fetch_all_state(self, sync_mode_from_daemon: bool = False) -> None:
        try:
            st_resp, cat_resp, conv_resp, doc_resp = await asyncio.gather(
                self._http.get("/api/status"),
                self._http.get("/api/catalog"),
                self._http.get("/api/conversations"),
                self._http.get("/api/rag/documents"),
                return_exceptions=True,
            )
            if isinstance(st_resp, httpx.Response) and st_resp.status_code == 200:
                self._status_cache = st_resp.json()
                if sync_mode_from_daemon:
                    cfg_mode = (self._status_cache.get("config") or {}).get("routing_mode")
                    if cfg_mode in MODE_CYCLE and self.routing_mode == "auto":
                        self.routing_mode = cfg_mode
            if isinstance(cat_resp, httpx.Response) and cat_resp.status_code == 200:
                self._catalog_cache = cat_resp.json()
            if isinstance(conv_resp, httpx.Response) and conv_resp.status_code == 200:
                data = conv_resp.json()
                if isinstance(data, list):
                    self._conversations_cache = data
            if isinstance(doc_resp, httpx.Response) and doc_resp.status_code == 200:
                data = doc_resp.json()
                if isinstance(data, list):
                    self._docs_cache = data
        except Exception:
            pass

        self._update_hero_and_sidebar()
        self._refresh_status_bar()

    async def _refresh_conversations_list(self) -> None:
        with contextlib.suppress(Exception):
            resp = await self._http.get("/api/conversations")
            if resp.status_code == 200 and isinstance(resp.json(), list):
                self._conversations_cache = resp.json()
                self._populate_conv_options()

    def _populate_conv_options(self) -> None:
        opt_list = self.query_one("#conv-options", OptionList)
        signature = (
            self.conversation_id,
            [
                (
                    str(conv.get("id", "")),
                    str(conv.get("title", t("tui.sb.untitled")))[:24],
                    int(conv.get("message_count", 0)),
                )
                for conv in self._conversations_cache[:25]
            ],
        )
        if getattr(self, "_conv_options_signature", None) == signature:
            return
        self._conv_options_signature = signature
        opt_list.clear_options()
        for conv in self._conversations_cache[:25]:
            cid = str(conv.get("id", ""))
            title = str(conv.get("title", t("tui.sb.untitled")))[:24]
            count = int(conv.get("message_count", 0))
            mark = "● " if cid == self.conversation_id else "○ "
            style = "bold #58a6ff" if cid == self.conversation_id else "#c9d1d9"
            label = Text()
            label.append(mark, style=style)
            label.append(f"{title} ", style=style)
            label.append(f"({count})", style="#6b7488")
            opt_list.add_option(Option(label, id=f"conv:{cid}"))

    def _update_hero_and_sidebar(self) -> None:
        with contextlib.suppress(Exception):
            self.query_one("#hero-meta", Static).update(self._build_hero_meta_text())

        if self._status_cache:
            hw = self._status_cache.get("hardware") or {}
            rt = self._status_cache.get("local_runtime") or {}
            tot = float(hw.get("ram_total_gb", 1.0))
            avail = float(hw.get("ram_available_gb", 0.0))
            used = max(0.0, tot - avail)
            bar = _ram_bar(used, tot, width=11)
            rt_state = rt.get("state", "stopped")
            if rt_state == "ready" and rt.get("model_id"):
                rss_val = float(rt.get("rss_mb", 0))
                rt_line = f"[bold #3fb950]● {rt['model_id']}[/bold #3fb950]\nRSS: {rss_val:.0f} MB"
            else:
                rec_id = ((self._status_cache.get("recommended") or {}).get("model") or {}).get(
                    "id", "auto"
                )
                rt_line = f"[#7d879c]○ parado[/#7d879c] (pronto: {rec_id})"

            hw_card = (
                f"Backend: [bold]{str(hw.get('best_backend', 'cpu')).upper()}[/bold] "
                f"(tier {hw.get('tier', '-')})\n"
                f"RAM [{bar}] {used:.1f}/{tot:.1f}G\n"
                f"{rt_line}"
            )
            with contextlib.suppress(Exception):
                self.query_one("#sb-hw-card", Static).update(hw_card)

        rag_state = (
            "[bold #3fb950]✓ ATIVO[/bold #3fb950]" if self.use_rag else "[#7d879c]○ OFF[/#7d879c]"
        )
        doc_lines = [f"Status: {rag_state} ({len(self._docs_cache)} docs)"]
        for d in self._docs_cache[:5]:
            doc_lines.append(f"• {str(d.get('title', ''))[:20]} ({d.get('chunk_count', 0)})")
        if not self._docs_cache:
            doc_lines.append("[#6b7488]Use /rag add <caminho>[/#6b7488]")
        with contextlib.suppress(Exception):
            self.query_one("#sb-rag-card", Static).update("\n".join(doc_lines))

        self._populate_conv_options()

    def _refresh_status_bar(self) -> None:
        badge_txt, badge_style = MODE_BADGES[self.routing_mode]
        left = Text()
        left.append(f" {badge_txt} ", style=badge_style)
        left.append(" │ ", style="#2d3548")

        active_local = None
        ctx_limit = 0
        if self._status_cache:
            rt = self._status_cache.get("local_runtime") or {}
            if rt.get("state") == "ready":
                active_local = rt.get("model_id")
                ctx_limit = int((rt.get("plan") or {}).get("ctx_size") or 0)
            if not ctx_limit:
                ctx_limit = int(
                    (self._status_cache.get("recommended") or {}).get("ctx_size") or 4096
                )

        shown_model = (
            f"auto -> {active_local}"
            if (self.current_model == "auto" and active_local and self.routing_mode == "local")
            else self.current_model
        )
        left.append(shown_model, style="bold #e6eaf2")

        left.append(" │ ", style="#2d3548")
        if self.use_rag:
            left.append(f"✓ RAG ({len(self._docs_cache)})", style="bold #3fb950")
        else:
            left.append(f"○ RAG off ({len(self._docs_cache)})", style="#7d879c")

        if self.messages_history and ctx_limit > 0:
            used_tok = sum(_estimate_tokens(m.get("content", "")) for m in self.messages_history)
            pct = min(100, round((used_tok / ctx_limit) * 100))
            pct_style = "#ef5350" if pct >= 85 else ("#e0a458" if pct >= 65 else "#7d879c")
            left.append(" │ ", style="#2d3548")
            left.append(f"ctx {pct}%", style=pct_style)

        if self.is_streaming:
            left.append(" │ ", style="#2d3548")
            left.append("▞ gerando...", style="bold #e07a5f")

        with contextlib.suppress(Exception):
            self.query_one("#status-left", Static).update(left)

    def _set_mascot_pose(self, pose: str) -> None:
        with contextlib.suppress(Exception):
            self.query_one("#hero-mascot", Static).update(_render_tico(pose))

    def _append_notice(self, message: str, style: str = "#7d879c") -> Static:
        """Mount a one-line notice and return it, so it can be updated in place.

        A download that reports progress must rewrite its own line; appending a
        new one each second would bury the conversation under a transcript of
        the progress bar.
        """
        transcript = self.query_one("#transcript", VerticalScroll)
        txt = Text(f"  ⎿  {message}", style=style)
        notice = Static(txt, classes="turn-notice")
        transcript.mount(notice)
        transcript.scroll_end(animate=False)
        return notice

    # --- Floating `/` & `@file` Autocomplete Popup ---

    @on(TextArea.Changed, "#composer-input")
    def _on_composer_changed(self, event: TextArea.Changed) -> None:
        composer = self.query_one("#composer-input", ComposerInput)
        # Auto-size composer height between 1 and 6 lines
        line_count = max(1, min(6, composer.text.count("\n") + 1))
        composer.styles.height = line_count

        if self._suppress_completion_once:
            self._suppress_completion_once = False
            self._hide_popup()
            return

        trigger = detect_active_trigger(composer.text, composer.linear_cursor_offset())
        if trigger is None:
            self._hide_popup()
            return

        candidates = suggest_completions(
            trigger,
            self.scanner,
            limit=None if trigger.kind == "slash" else 8,
        )
        if not candidates:
            self._hide_popup()
            return

        self._active_trigger = trigger
        self._popup_candidates = candidates
        popup = self.query_one("#completion-popup", OptionList)
        popup.clear_options()
        for item in candidates:
            row = Text()
            icon = "⌘ " if item.kind == "slash" else "◇ "
            row.append(icon, style="#58a6ff" if item.kind == "slash" else "#e07a5f")
            row.append(f"{item.label:<22}", style="bold #e6eaf2")
            row.append(item.description, style="#7d879c")
            if item.shortcut:
                row.append(f"  [{item.shortcut}]", style="#58a6ff")
            popup.add_option(Option(row))

        popup.highlighted = 0
        popup.add_class("visible")
        composer.popup_open = True

    def _hide_popup(self) -> None:
        self._active_trigger = None
        self._popup_candidates = []
        popup = self.query_one("#completion-popup", OptionList)
        popup.remove_class("visible")
        self.query_one("#composer-input", ComposerInput).popup_open = False

    @on(ComposerInput.PopupNavigate)
    def _on_popup_nav(self, event: ComposerInput.PopupNavigate) -> None:
        popup = self.query_one("#completion-popup", OptionList)
        if event.delta > 0:
            popup.action_cursor_down()
        else:
            popup.action_cursor_up()

    @on(ComposerInput.PopupDismiss)
    def _on_popup_dismiss(self) -> None:
        self._hide_popup()

    @on(ComposerInput.PopupAccept)
    def _on_popup_accept(self) -> None:
        self._accept_highlighted_completion()

    @on(OptionList.OptionSelected, "#completion-popup")
    def _on_popup_clicked(self, _event: OptionList.OptionSelected) -> None:
        self._accept_highlighted_completion()

    def _accept_highlighted_completion(self) -> None:
        popup = self.query_one("#completion-popup", OptionList)
        idx = popup.highlighted
        if (
            self._active_trigger is None
            or idx is None
            or not (0 <= idx < len(self._popup_candidates))
        ):
            self._hide_popup()
            return

        chosen = self._popup_candidates[idx]
        composer = self.query_one("#composer-input", ComposerInput)
        new_text, new_cursor = apply_completion(composer.text, self._active_trigger, chosen.value)
        self._hide_popup()
        self._suppress_completion_once = True
        composer.set_text_and_cursor(new_text, new_cursor)
        composer.focus()

    # --- History Recall & Mode Cycling ---

    @on(ComposerInput.HistoryRecall)
    def _on_history_recall(self, event: ComposerInput.HistoryRecall) -> None:
        if not self.prompt_history:
            return
        self._history_cursor = max(
            0, min(len(self.prompt_history), self._history_cursor + event.delta)
        )
        composer = self.query_one("#composer-input", ComposerInput)
        self._suppress_completion_once = True
        if self._history_cursor < len(self.prompt_history):
            recalled = self.prompt_history[self._history_cursor]
            composer.set_text_and_cursor(recalled, len(recalled))
        else:
            composer.set_text_and_cursor("", 0)

    @on(ComposerInput.CycleModeRequested)
    async def _on_cycle_mode(self) -> None:
        await self.action_cycle_mode()

    async def action_cycle_mode(self) -> None:
        idx = MODE_CYCLE.index(self.routing_mode)
        self.routing_mode = MODE_CYCLE[(idx + 1) % len(MODE_CYCLE)]
        self._refresh_status_bar()
        with contextlib.suppress(Exception):
            await self._http.patch("/api/config", json={"routing_mode": self.routing_mode})
        # Sem notificacao no transcript: o modo ja aparece na barra de status.

    # --- Key & Sidebar Actions ---

    def action_toggle_sidebar(self) -> None:
        sb = self.query_one("#sidebar", VerticalScroll)
        if sb.has_class("visible"):
            sb.remove_class("visible")
        else:
            sb.add_class("visible")
        self.query_one("#composer-input", ComposerInput).focus()

    def action_open_help(self) -> None:
        self.push_screen(HelpModal())

    async def action_open_model_picker(self) -> None:
        await self._fetch_all_state()
        choices = build_model_choices(self._catalog_cache, self._status_cache)

        def _after_pick(selected: str | None) -> None:
            if selected:
                self._apply_selected_model(selected)
            self.query_one("#composer-input", ComposerInput).focus()

        self.push_screen(ModelPickerModal(choices, self.current_model), _after_pick)

    @work(exclusive=True, group="model_switch")
    async def _apply_selected_model(self, model_id: str) -> None:
        self.current_model = model_id
        self._refresh_status_bar()

        if model_id == "auto" or "/" in model_id:
            if "/" in model_id:
                prefix = model_id.split("/", 1)[0]
                if prefix in {"groq", "gemini", "openrouter"} and self.routing_mode == "local":
                    self.routing_mode = "auto"
                    self._refresh_status_bar()
            self._append_notice(
                f'✓ {t("tui.notice.target_set", model_id=model_id)}', style="#58a6ff"
            )
            return

        notice = self._append_notice(
            f"▞ Carregando {model_id} no llama-server (baixa automaticamente se necessario)...",
            style="#e07a5f",
        )

        async def _watch_download() -> None:
            """Rewrite the notice with download progress while /api/local/start runs.

            The start request blocks for the whole download - gigabytes, on a
            first run - and reports nothing until it returns. /api/status is
            readable throughout because it never takes the runtime lock, so
            polling it is the only way to see the work from here.
            """
            try:
                while True:
                    await asyncio.sleep(1.0)
                    try:
                        st = await self._http.get("/api/status", timeout=5.0)
                        dl = (st.json().get("local_runtime") or {}).get("download")
                    except Exception:
                        continue  # a blip must not kill the watcher
                    if not dl:
                        continue
                    done_gb = dl.get("downloaded_bytes", 0) / 1e9
                    total_b = dl.get("total_bytes", 0)
                    if total_b > 0:
                        msg = t(
                            "tui.notice.downloading",
                            model_id=dl.get("model_id", model_id),
                            pct=f"{100 * dl['downloaded_bytes'] / total_b:.0f}",
                            done=f"{done_gb:.2f}",
                            total=f"{total_b / 1e9:.2f}",
                        )
                    else:
                        # No content-length: a percentage would be invented, and
                        # a bar that lies reads as a bar that is stuck.
                        msg = t(
                            "tui.notice.downloading_unsized",
                            model_id=dl.get("model_id", model_id),
                            done=f"{done_gb:.2f}",
                        )
                    notice.update(Text(f"  ⎿  ▞ {msg}", style="#e07a5f"))
            except asyncio.CancelledError:
                raise

        watcher = asyncio.ensure_future(_watch_download())
        try:
            resp = await self._http.post(
                "/api/local/start",
                json={"model_id": model_id, "auto_download": True},
                timeout=httpx.Timeout(10.0, read=600.0),
            )
            if resp.status_code >= 400:
                detail = resp.text[:200]
                self._append_notice(
                    f'✗ {t("tui.notice.load_failed", model_id=model_id, detail=detail)}',
                    "#ef5350",
                )
                return
            rt = resp.json()
            rss = float(rt.get("rss_mb", 0.0))
            self._append_notice(
                f'✓ {t("tui.notice.local_ready", model_id=model_id, rss=f"{rss:.0f}")}',
                "#3fb950",
            )
            await self._fetch_all_state()
        except Exception as exc:
            self._append_notice(
                f'✗ {t("tui.notice.start_failed", model_id=model_id, error=describe(exc))}',
                "#ef5350",
            )
        finally:
            watcher.cancel()

    async def action_new_conversation(self) -> None:
        self.messages_history.clear()
        with contextlib.suppress(Exception):
            resp = await self._http.post("/api/conversations", json={"title": "Nova conversa"})
            if resp.status_code == 200:
                self.conversation_id = resp.json().get("id")
        await self._clear_turns_keep_hero()
        await self._refresh_conversations_list()
        self._refresh_status_bar()
        self._append_notice(f'✓ {t("tui.notice.new_chat")}', "#3fb950")

    async def action_clear_transcript(self) -> None:
        await self._clear_turns_keep_hero()
        self._refresh_status_bar()

    async def _clear_turns_keep_hero(self) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        for child in list(transcript.children):
            if child.id != "hero-card":
                await child.remove()

    def action_cancel_or_dismiss(self) -> None:
        if isinstance(self.screen, ModalScreen):
            self.screen.dismiss(None)
            return
        composer = self.query_one("#composer-input", ComposerInput)
        if composer.popup_open:
            self._hide_popup()
            return
        if self.is_streaming and self._active_stream_worker is not None:
            # Cancelamento cooperativo: o laco SSE le este evento e marca
            # interrupted=True, preservando o texto ja recebido.
            if self._stream_cancel_event is not None:
                self._stream_cancel_event.set()
            else:
                self._active_stream_worker.cancel()

    def action_quit_app(self) -> None:
        if self._active_stream_worker is not None:
            self._active_stream_worker.cancel()
        self.exit(0)

    # --- Sidebar Button & Conversation Click Handlers ---

    @on(Button.Pressed, "#btn-stop-local")
    async def _on_stop_local_pressed(self) -> None:
        await self._stop_local_engine()
        with contextlib.suppress(Exception):
            self.query_one("#composer-input", ComposerInput).focus()

    @on(Button.Pressed, "#btn-toggle-rag")
    def _on_toggle_rag_pressed(self) -> None:
        self.use_rag = not self.use_rag
        self._update_hero_and_sidebar()
        self._refresh_status_bar()
        state_lbl = "ativado" if self.use_rag else "desativado"
        self._append_notice(f"✓ RAG local {state_lbl}", "#3fb950" if self.use_rag else "#7d879c")
        with contextlib.suppress(Exception):
            self.query_one("#composer-input", ComposerInput).focus()

    @on(Button.Pressed, "#btn-new-conv")
    async def _on_new_conv_pressed(self) -> None:
        await self.action_new_conversation()
        with contextlib.suppress(Exception):
            self.query_one("#composer-input", ComposerInput).focus()

    @on(OptionList.OptionSelected, "#conv-options")
    async def _on_conversation_selected(self, event: OptionList.OptionSelected) -> None:
        opt_id = event.option_id or ""
        if not opt_id.startswith("conv:"):
            return
        cid = opt_id.split("conv:", 1)[1]
        await self._load_conversation(cid)

    @on(events.Click, "#transcript")
    def _on_transcript_click(self, event: events.Click) -> None:
        self.query_one("#composer-input", ComposerInput).focus()
        event.stop()

    @on(events.Click, "#composer-frame")
    def _on_composer_frame_click(self, event: events.Click) -> None:
        if getattr(event, "button", None) == 2:
            return
        self.query_one("#composer-input", ComposerInput).focus()
        event.stop()

    @on(events.Click, "#composer-caret")
    def _on_composer_caret_click(self, event: events.Click) -> None:
        self.query_one("#composer-input", ComposerInput).focus()
        event.stop()

    async def _load_conversation(self, conv_id: str) -> None:
        try:
            resp = await self._http.get(f"/api/conversations/{conv_id}/messages")
            if resp.status_code != 200:
                self._append_notice(f'✗ {t("tui.notice.conv_not_found")}', "#ef5350")
                return
            msgs = resp.json()
        except Exception as exc:
            self._append_notice(f'✗ {t("tui.notice.conv_load_failed", error=exc)}', "#ef5350")
            return

        self.conversation_id = conv_id
        self.messages_history = [
            {"role": m["role"], "content": m["content"]}
            for m in msgs
            if m.get("role") in {"user", "assistant", "system"}
        ]
        await self._clear_turns_keep_hero()
        transcript = self.query_one("#transcript", VerticalScroll)

        for m in msgs:
            role = m.get("role")
            if role == "user":
                await transcript.mount(UserTurnWidget(str(m.get("content", ""))))
            elif role == "assistant":
                turn = AssistantTurnWidget(self.routing_mode)
                await transcript.mount(turn)
                await turn.markdown_widget.update(str(m.get("content", "")))
                turn.finish(
                    provider=str(m.get("provider") or "historico"),
                    model=str(m.get("model") or ""),
                    fallback=bool(m.get("fallback_used")),
                    ttft_s=None,
                    total_text=str(m.get("content", "")),
                    rag_sources=[],
                )

        transcript.scroll_end(animate=False)
        self._populate_conv_options()
        self._refresh_status_bar()
        with contextlib.suppress(Exception):
            self.query_one("#composer-input", ComposerInput).focus()

    async def _stop_local_engine(self) -> None:
        try:
            await self._http.post("/api/local/stop")
            self._append_notice("✓ Motor local encerrado — RAM/VRAM liberadas", "#3fb950")
            await self._fetch_all_state()
        except Exception as exc:
            self._append_notice(f'✗ {t("tui.notice.stop_failed", error=exc)}', "#ef5350")

    # --- Submission & Slash Commands ---

    @on(ComposerInput.Submitted)
    async def _on_composer_submitted(self, event: ComposerInput.Submitted) -> None:
        raw = event.text.strip()
        if not raw:
            return

        composer = self.query_one("#composer-input", ComposerInput)
        self._hide_popup()
        self._suppress_completion_once = True
        composer.load_text("")
        composer.styles.height = 1

        self.prompt_history.append(raw)
        self._history_cursor = len(self.prompt_history)

        if raw.startswith("/"):
            await self._execute_slash_command(raw)
            return

        if self.is_streaming:
            self._append_notice(
                f'⚠ {t("tui.notice.busy")}', "#e0a458"
            )
            return

        resolved = resolve_at_mentions(raw, root=self.workspace_root)
        transcript = self.query_one("#transcript", VerticalScroll)
        await transcript.mount(UserTurnWidget(resolved.display_text, resolved.attachments))
        assistant_turn = AssistantTurnWidget(self.routing_mode)
        await transcript.mount(assistant_turn)
        transcript.scroll_end(animate=False)

        self._active_stream_worker = self._stream_turn_worker(resolved.llm_text, assistant_turn)

    async def _execute_slash_command(self, raw_cmd: str) -> None:
        parts = raw_cmd.strip().split(maxsplit=2)
        cmd = parts[0].lower()

        if cmd in {"/sair", "/exit", "/quit", "/q"}:
            self.action_quit_app()
            return
        if cmd in {"/help", "/?", "/ajuda"}:
            self.action_open_help()
            return
        if cmd == "/sidebar":
            self.action_toggle_sidebar()
            return
        if cmd == "/clear":
            await self.action_clear_transcript()
            return
        if cmd == "/new":
            await self.action_new_conversation()
            return
        if cmd == "/stop":
            await self._stop_local_engine()
            return
        if cmd == "/status":
            await self._fetch_all_state()
            if not self._status_cache:
                self._append_notice(f'✗ {t("tui.notice.daemon_silent")}', "#ef5350")
                return
            hw = self._status_cache["hardware"]
            rt = self._status_cache["local_runtime"]
            rt_desc = (
                f"{rt['model_id']} ({rt['rss_mb']:.0f} MB RSS)"
                if rt["state"] == "ready"
                else rt["state"]
            )
            self._append_notice(
                t(
                    "tui.notice.hw_line",
                    cpu=hw["cpu_brand"],
                    backend=hw["best_backend"],
                    ram=f"{hw['ram_available_gb']:.1f}",
                    runtime=rt_desc,
                ),
                "#58a6ff",
            )
            return
        if cmd == "/mode":
            if len(parts) < 2:
                await self.action_cycle_mode()
                return
            cand = parts[1].lower()
            if cand not in MODE_CYCLE:
                self._append_notice(f'✗ {t("tui.notice.mode_usage")}', "#ef5350")
                return
            self.routing_mode = cand  # type: ignore[assignment]
            self._refresh_status_bar()
            with contextlib.suppress(Exception):
                await self._http.patch("/api/config", json={"routing_mode": cand})
            self._append_notice(f'✓ {t("tui.notice.mode_set", mode=cand)}', "#3fb950")
            return
        if cmd == "/model":
            if len(parts) < 2:
                await self.action_open_model_picker()
                return
            self._apply_selected_model(parts[1].strip())
            return
        if cmd == "/rag":
            sub = parts[1].lower() if len(parts) >= 2 else ""
            if sub in {"on", "1", "true"}:
                self.use_rag = True
            elif sub in {"off", "0", "false"}:
                self.use_rag = False
            elif sub == "list":
                await self._fetch_all_state()
                if not self._docs_cache:
                    self._append_notice(t("tui.notice.no_docs"))
                else:
                    names = ", ".join(
                        f"{d['title']} ({d['chunk_count']})" for d in self._docs_cache[:8]
                    )
                    self._append_notice(t("tui.notice.rag_docs", names=names), "#58a6ff")
                return
            elif sub == "add" and len(parts) >= 3:
                path_arg = parts[2].strip().strip('"')
                self._append_notice(f'▞ {t("tui.notice.indexing", path=path_arg)}', "#e07a5f")
                try:
                    resp = await self._http.post(
                        "/api/rag/ingest/path",
                        json={"path": path_arg, "recursive": True},
                    )
                    if resp.status_code >= 400:
                        detail = resp.text[:180]
                        self._append_notice(
                            f'✗ {t("tui.notice.index_failed", error=detail)}', "#ef5350"
                        )
                        return
                    count = resp.json().get("ingested", 0)
                    self.use_rag = True
                    await self._fetch_all_state()
                    self._append_notice(
                        f"✓ {count} arquivo(s) indexado(s) no SQLite FTS5 e RAG ativado",
                        "#3fb950",
                    )
                except Exception as exc:
                    self._append_notice(f'✗ {t("tui.notice.rag_error", error=exc)}', "#ef5350")
                return
            else:
                self.use_rag = not self.use_rag
            self._update_hero_and_sidebar()
            self._refresh_status_bar()
            self._append_notice(
                f"✓ RAG {'ativado' if self.use_rag else 'desativado'}",
                "#3fb950" if self.use_rag else "#7d879c",
            )
            return
        if cmd == "/history":
            sb = self.query_one("#sidebar", Vertical)
            if not sb.has_class("visible"):
                sb.add_class("visible")
            await self._refresh_conversations_list()
            self._append_notice(
                t("tui.notice.pick_conversation"), "#58a6ff"
            )
            return

        self._append_notice(f'⚠ {t("tui.notice.unknown_command", cmd=cmd)}', "#e0a458")

    # --- Async SSE Streaming Worker ---

    @work(exclusive=True, group="chat_stream")
    async def _stream_turn_worker(
        self, llm_user_text: str, turn_widget: AssistantTurnWidget
    ) -> None:
        self.is_streaming = True
        cancel_ev = asyncio.Event()
        self._stream_cancel_event = cancel_ev
        self._set_mascot_pose("thinking")
        self._refresh_status_bar()

        self.messages_history.append({"role": "user", "content": llm_user_text})
        payload: dict[str, Any] = {
            "model": self.current_model,
            "messages": self.messages_history,
            "mode": self.routing_mode,
            "use_rag": self.use_rag,
            "stream": True,
            # Harmless when the daemon has tools disabled: it ignores use_tools
            # and streams a normal completion. When enabled, tool steps render
            # and write/exec tools prompt for approval here in the TUI.
            "use_tools": True,
            "interactive": True,
            # The TUI knows its own locale, so the answer's language is declared
            # rather than guessed from a context full of English tool output.
            "language": active_locale(),
        }
        if self.conversation_id:
            payload["conversation_id"] = self.conversation_id

        provider = self.routing_mode
        used_model = self.current_model
        fallback = False
        rag_sources: list[dict[str, Any]] = []
        ttft_s: float | None = None
        collected: list[str] = []
        interrupted = False
        error_msg: str | None = None
        cancel_wait: asyncio.Future[bool] | None = None
        resp: httpx.Response | None = None
        pacer = PacedEmitter()
        # md_stream.write is awaited from both the SSE loop and the pacing
        # ticker, and interleaving two writes would corrupt the rendered
        # Markdown mid-block.
        paint_lock = asyncio.Lock()

        transcript = self.query_one("#transcript", VerticalScroll)
        md_stream = Markdown.get_stream(turn_widget.markdown_widget)

        async def _consume() -> None:
            nonlocal provider, used_model, fallback, rag_sources, ttft_s, error_msg, resp
            # send(stream=True) em vez de `async with .stream(...)`: assim o
            # fechamento da conexao pode ir para background, sem travar a UI.
            resp = await self._http.send(
                self._http.build_request("POST", "/v1/chat/completions", json=payload),
                stream=True,
            )
            if resp.status_code >= 400:
                raw_err = (await resp.aread()).decode("utf-8", errors="replace").strip()
                error_msg = f"HTTP {resp.status_code}: {raw_err[:200]}"
                await md_stream.write(t("tui.error.generation_failed", error=error_msg))
            else:
                provider = resp.headers.get("X-Tico-Provider", provider)
                used_model = resp.headers.get("X-Tico-Model", used_model)
                fallback = resp.headers.get("X-Tico-Fallback") == "true"
                turn_widget.set_engine(provider, used_model, fallback=fallback)
                thinking_parts: list[str] = []
                thinking_flushed = False

                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(chunk.get("tico"), dict):
                        pmeta = chunk["tico"]
                        provider = str(pmeta.get("provider", provider))
                        used_model = str(pmeta.get("model", used_model))
                        fallback = bool(pmeta.get("fallback_used", fallback))
                        turn_widget.set_engine(provider, used_model, fallback=fallback)

                    if isinstance(chunk.get("rag_sources"), list):
                        rag_sources = chunk["rag_sources"]

                    step = chunk.get("tico_tool_step")
                    if isinstance(step, dict):
                        key = "tui.tools.step_ran" if step.get("executed") else (
                            "tui.tools.step_denied"
                        )
                        preview = next(
                            (
                                ln.strip()
                                for ln in str(step.get("content_preview") or "").splitlines()
                                if ln.strip()
                            ),
                            "",
                        )
                        line = t(key, tool=step.get("tool", "?"), access=step.get("access", "?"))
                        if preview:
                            snippet = preview[:90] + ("…" if len(preview) > 90 else "")
                            line = f"{line.rstrip()}\n> `{snippet.replace('`', '')}`\n\n"
                        async with paint_lock:
                            await md_stream.write(line)
                        continue

                    approval = chunk.get("tico_tool_approval")
                    if isinstance(approval, dict):
                        approved = await self.push_screen_wait(ToolApprovalModal(approval))
                        with contextlib.suppress(Exception):
                            await self._http.post(
                                f"/v1/tool_approvals/{approval['id']}",
                                json={"approved": bool(approved)},
                            )
                        continue

                    delta = (chunk.get("choices") or [{}])[0].get("delta") or {}
                    thought = delta.get("reasoning_content")
                    if isinstance(thought, str) and thought:
                        thinking_parts.append(thought)
                        continue
                    tok = delta.get("content")
                    if isinstance(tok, str) and tok:
                        if thinking_parts and not thinking_flushed:
                            thinking_flushed = True
                            full_thought = "".join(thinking_parts).strip()
                            first_line = next(
                                (ln.strip() for ln in full_thought.splitlines() if ln.strip()),
                                "",
                            )
                            snippet = first_line[:90] + ("…" if len(first_line) > 90 else "")
                            summary = f"> *Raciocínio ({len(full_thought)} chars): {snippet}*\n\n"
                            async with paint_lock:
                                await md_stream.write(summary)
                        if ttft_s is None:
                            ttft_s = turn_widget.mark_first_token()
                        collected.append(tok)
                        # Painted in blocks rather than token by token: at the
                        # few tokens per second a CPU-bound model produces, one
                        # fragment per update reads as stuttering. See
                        # cli/stream_pacing.py.
                        ready = pacer.feed(tok)
                        if ready:
                            async with paint_lock:
                                await md_stream.write(ready)
                            transcript.scroll_end(animate=False)

        async def _pace_ticker() -> None:
            """Animate the held-block indicator and rescue a stalled buffer.

            ``pacer.feed`` only runs when a token arrives, so a stream that goes
            quiet would leave its last block invisible until the connection
            closed. This also drives the dots: without them, the deliberate
            wait between blocks is indistinguishable from a hang.
            """
            frame = 0
            try:
                while True:
                    await asyncio.sleep(0.12)
                    overdue = pacer.due()
                    if overdue:
                        async with paint_lock:
                            await md_stream.write(overdue)
                        transcript.scroll_end(animate=False)
                    turn_widget.set_pacing(pacer.holding, frame)
                    frame += 1
            except asyncio.CancelledError:
                turn_widget.set_pacing(False)
                raise

        try:
            # Corrida unica: toda a fase de rede (abrir a resposta E ler as
            # linhas) contra o pedido de cancelamento. Qualquer await da task
            # interna pode ser o que bloqueia, entao protegemos o conjunto.
            pace_task = asyncio.ensure_future(_pace_ticker())
            net_task = asyncio.ensure_future(_consume())
            cancel_wait = asyncio.ensure_future(cancel_ev.wait())
            done, _ = await asyncio.wait(
                {net_task, cancel_wait}, return_when=asyncio.FIRST_COMPLETED
            )
            if cancel_wait in done:
                net_task.cancel()
                interrupted = True
            else:
                net_task.result()
        except Exception as exc:
            error_msg = describe(exc)
            await md_stream.write(t("tui.error.connection", error=error_msg))
        finally:
            if cancel_wait is not None and not cancel_wait.done():
                cancel_wait.cancel()
            pace_task.cancel()
            # The tail of a response only ever reaches the screen through
            # flush(); without it the last partial block is silently dropped.
            tail = pacer.flush()
            if tail:
                async with paint_lock:
                    await md_stream.write(tail)
            turn_widget.set_pacing(False)
            if resp is not None:
                asyncio.create_task(resp.aclose())
            await md_stream.stop()
            full_text = "".join(collected)
            if full_text:
                self.messages_history.append({"role": "assistant", "content": full_text})
            elif error_msg or interrupted:
                self.messages_history.pop()

            turn_widget.finish(
                provider=provider,
                model=used_model,
                fallback=fallback,
                ttft_s=ttft_s,
                total_text=full_text,
                rag_sources=rag_sources,
                interrupted=interrupted,
                error_msg=error_msg,
            )
            self.is_streaming = False
            self._stream_cancel_event = None
            self._set_mascot_pose("default")
            self._refresh_status_bar()
            transcript.scroll_end(animate=False)
            await self._refresh_conversations_list()
