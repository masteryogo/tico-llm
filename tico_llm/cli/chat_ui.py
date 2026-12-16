"""Polished terminal chat UI (TTY Live Markdown + telemetry + slash commands + pipe mode)."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx
from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import Completer, Completion, PathCompleter
from prompt_toolkit.document import Document
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.styles import Style as PTStyle
from rich.console import Group
from rich.live import Live
from rich.markdown import Markdown
from rich.table import Table
from rich.text import Text

from tico_llm import __version__
from tico_llm.cli.i18n import t
from tico_llm.cli.theme import (
    EXIT_OK,
    EXIT_UNAVAILABLE,
    EXIT_USAGE,
    CLIContext,
    StatusField,
    cursor_guard,
    render_status_line,
    wordmark,
)
from tico_llm.core.auth import read_token
from tico_llm.core.config import RoutingMode, default_data_dir, load_settings
from tico_llm.core.errors import describe


def daemon_headers() -> dict[str, str]:
    """Authorization header for daemons that require a token.

    A loopback daemon issues no token and ignores the header, so sending it
    unconditionally keeps local and remote usage on one code path.
    """
    token = read_token(load_settings(create_dirs=False))
    return {"Authorization": f"Bearer {token}"} if token else {}


@dataclass
class ChatSessionState:
    url: str
    model: str = "auto"
    mode: RoutingMode = "auto"
    use_rag: bool = False
    conversation_id: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)
    recent_conversations: list[dict[str, Any]] = field(default_factory=list)
    # Cached daemon facts so header, status line and prompt toolbar never disagree
    local_label: str = "sob demanda"
    local_ready: bool = False
    docs_count: int = 0
    ctx_limit: int = 0
    prompt_session: Any = None


class ManagedDaemonProcess:
    """Auto-starts `tico serve` when targeting localhost and cleans up on exit."""

    def __init__(self, url: str, ctx: CLIContext, auto_start: bool = True) -> None:
        self.url = url.rstrip("/")
        self.ctx = ctx
        self.auto_start = auto_start
        self._proc: subprocess.Popen[bytes] | None = None

    def _is_healthy(self) -> bool:
        try:
            resp = httpx.get(f"{self.url}/health", headers=daemon_headers(), timeout=1.2)
            return resp.status_code == 200
        except Exception:
            return False

    def _is_local_url(self) -> tuple[bool, str, int]:
        parsed = urlparse(self.url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 8000
        is_local = host in {"127.0.0.1", "localhost"}
        return is_local, host, port

    def ensure_running(self) -> bool:
        if self._is_healthy():
            return True
        is_local, host, port = self._is_local_url()
        if not self.auto_start or not is_local:
            return False

        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        cmd = [
            sys.executable,
            "-m",
            "tico_llm.cli.main",
            "serve",
            "--host",
            host,
            "--port",
            str(port),
        ]
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )

        deadline = time.monotonic() + 14.0
        if self.ctx.stderr_tty:
            with self.ctx.err.status(
                f'[accent]{t("chat.starting_daemon", host=host, port=port)}[/accent]',
                spinner="dots",
            ):
                while time.monotonic() < deadline:
                    if self._is_healthy():
                        return True
                    if self._proc.poll() is not None:
                        break
                    time.sleep(0.3)
        else:
            self.ctx.log_line("daemon", t("chat.starting_daemon", host=host, port=port))
            while time.monotonic() < deadline:
                if self._is_healthy():
                    return True
                if self._proc.poll() is not None:
                    break
                time.sleep(0.3)

        self.stop()
        return False

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, round(len(text) / 4.0))


def _fetch_status_safe(url: str) -> dict[str, Any] | None:
    try:
        resp = httpx.get(f"{url}/api/status", headers=daemon_headers(), timeout=2.5)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def _refresh_status_cache(state: ChatSessionState) -> None:
    """Pull daemon state once so welcome, status line and toolbar stay consistent."""
    st = _fetch_status_safe(state.url)
    if not st:
        state.local_label = "daemon offline"
        state.local_ready = False
        return

    rt = st.get("local_runtime") or {}
    rec_id = ((st.get("recommended") or {}).get("model") or {}).get("id", "auto")
    if rt.get("state") == "ready" and rt.get("model_id"):
        rss = rt.get("rss_mb") or 0
        state.local_label = f"{rt['model_id']} ({rss:.0f} MB)"
        state.local_ready = True
    else:
        state.local_label = f"pronto p/ {rec_id}"
        state.local_ready = False

    state.docs_count = int((st.get("stats") or {}).get("documents", 0))
    state.ctx_limit = int((st.get("recommended") or {}).get("ctx_size", 0) or 0)
    if state.mode == "auto":
        cfg_mode = (st.get("config") or {}).get("routing_mode")
        if cfg_mode in {"local", "auto", "cloud_free"}:
            state.mode = cfg_mode


def _context_field(ctx: CLIContext, state: ChatSessionState) -> StatusField | None:
    """Report window usage as a percentage, which is what the user can act on.

    A raw token count means nothing without the limit beside it; a percentage is
    immediately readable, and the colour threshold warns before the conversation
    starts losing its own beginning.
    """
    if not state.ctx_limit or not state.history:
        return None

    used = sum(_estimate_tokens(m.get("content", "")) for m in state.history)
    pct = min(999, round(100 * used / state.ctx_limit))
    if pct >= 90:
        style, mark = "err", f" {ctx.sym.warn}"
    elif pct >= 70:
        style, mark = "warn", f" {ctx.sym.warn}"
    else:
        style, mark = "muted", ""
    return StatusField("ctx", f"{pct}%{mark}", style, drop_rank=1)


def _status_fields(ctx: CLIContext, state: ChatSessionState) -> list[StatusField]:
    """Session state in reading order; `drop_rank` decides what goes first."""
    engine_icon = ctx.sym.active if state.local_ready else ctx.sym.idle
    engine_text = state.local_label
    if ctx.tier != "wide" and " (" in engine_text:
        engine_text = engine_text.split(" (")[0]

    rag_text = (
        f"{ctx.sym.ok} RAG {state.docs_count} docs"
        if state.use_rag
        else f"{ctx.sym.idle} RAG off"
    )

    fields = [StatusField("modo", state.mode, "accent.bold", drop_rank=0)]
    fields.append(
        StatusField(
            "",
            f"{engine_icon} {engine_text}",
            "ok" if state.local_ready else "muted",
            drop_rank=3,
        )
    )
    ctx_field = _context_field(ctx, state)
    if ctx_field is not None:
        fields.append(ctx_field)
    fields.append(
        StatusField("", rag_text, "ok" if state.use_rag else "muted", drop_rank=2)
    )
    if state.model != "auto":
        fields.append(StatusField("alvo", state.model, drop_rank=4))
    return fields


def print_status_line(ctx: CLIContext, state: ChatSessionState) -> None:
    """Always exactly one line: drop the highest-ranked field until it fits.

    Truncating with an ellipsis keeps the width but loses the field that was cut
    halfway, which reads as a rendering bug. Dropping whole fields keeps every
    surviving value readable.
    """
    if not ctx.stdout_tty:
        return

    fields = _status_fields(ctx, state)
    # ctx.width clamps to a 40-column floor, which would claim a 36-column
    # terminal has room it does not have. Measure against the real console.
    limit = ctx.out.width or ctx.width
    line = render_status_line(ctx, fields)
    while len(fields) > 1 and line.cell_len > limit:
        victim = max(range(len(fields)), key=lambda i: fields[i].drop_rank)
        fields.pop(victim)
        line = render_status_line(ctx, fields)

    ctx.out.print(line, no_wrap=True, crop=True, overflow="ellipsis")


def _render_session_header(ctx: CLIContext, state: ChatSessionState) -> None:
    """The wordmark, with the facts that change what the next answer will be.

    The mascot used to live here and was removed for a good reason: three rows
    of Block Elements read as a character in a rendered image and fuse into a
    smudge in a terminal font. The wordmark avoids that by using two-column
    strokes, which stay separable at any sane font size - the lesson was about
    stroke width, not about having a mark at all.

    What sits beside it is chosen by the same rule as the desktop top bar:
    only state that changes the meaning of the next answer. The version,
    because a bug report without it is a guess; the routing mode and the
    model, because a local 7B and a cloud model are not the same claim.

    A narrow terminal gets the one-line form. Wrapping block letters turns a
    mark into noise, and the facts matter more than the decoration.
    """
    if not ctx.stdout_tty:
        return

    _refresh_status_cache(state)

    rows = wordmark()
    if ctx.tier == "narrow" or ctx.out.width < len(rows[0]) + 34:
        ctx.out.print(t("chat.banner", version=__version__, mode=ctx.sym.bullet))
        ctx.out.print()
        return

    facts = [
        f"[strong]v{__version__}[/strong] [muted]{ctx.sym.bullet}[/muted] "
        f"[muted]{t('chat.header_mode', mode=state.mode)}[/muted]",
        f"[muted]{t('chat.header_model', model=state.local_label)}[/muted]",
        f"[muted]{t('chat.header_help')}[/muted]",
    ]

    # The mark is four rows and the facts are three: the blank pairs with the
    # letters' bottom row, which keeps the text block optically centred.
    facts.append("")

    for row, fact in zip(rows, facts, strict=True):
        ctx.out.print(f"[accent.bold]{row}[/accent.bold]   {fact}")
    ctx.out.print()


def _engine_style(provider: str, fallback: bool) -> str:
    """Marker colour carries provenance: green=local, cyan=cloud, yellow=fallback."""
    if fallback:
        return "warn"
    if provider == "local":
        return "ok"
    if provider in {"groq", "gemini", "openrouter"}:
        return "accent"
    return "strong"


def _engine_label(ctx: CLIContext, provider: str, used_model: str, fallback: bool) -> str:
    """Name the model always; name the provider only when it is worth noticing.

    Local is the expected case, so spelling it out every turn is noise. A cloud
    provider or a fallback is exactly what the user needs to see.
    """
    if fallback:
        return f"{ctx.sym.warn} fallback {ctx.sym.arrow} {provider} {ctx.sym.arrow} {used_model}"
    if provider == "local":
        return used_model
    return f"{provider} {ctx.sym.arrow} {used_model}"


def execute_single_turn(
    ctx: CLIContext,
    state: ChatSessionState,
    user_text: str,
) -> int:
    """Send one turn to the daemon with TTY Live Markdown, plain pipe output, or --json."""
    state.history.append({"role": "user", "content": user_text})
    body: dict[str, Any] = {
        "model": state.model,
        "messages": state.history,
        "mode": state.mode,
        "use_rag": state.use_rag,
        "stream": not ctx.json_output,
    }
    if state.conversation_id:
        body["conversation_id"] = state.conversation_id

    # --- Machine-readable --json path ---
    if ctx.json_output:
        try:
            resp = httpx.post(
                f"{state.url}/v1/chat/completions",
                json=body,
                headers=daemon_headers(),
                timeout=httpx.Timeout(10.0, read=240.0),
            )
        except httpx.HTTPError as exc:
            state.history.pop()
            ctx.render_error(
                t("chat.daemon_unavailable"),
                t("chat.connect_failed", url=state.url, error=exc),
                fix="Execute `tico serve` ou verifique a URL informada em --url.",
            )
            return EXIT_UNAVAILABLE

        if resp.status_code >= 400:
            state.history.pop()
            ctx.render_error(
                t("chat.http_error", status=resp.status_code),
                resp.text.strip()[:300],
                fix=t("chat.check_doctor"),
            )
            return EXIT_UNAVAILABLE

        data = resp.json()
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        out_obj = {
            "content": content,
            "tico": data.get("tico", {}),
            "rag_sources": data.get("rag_sources", []),
        }
        sys.stdout.write(json.dumps(out_obj, ensure_ascii=False, indent=2) + "\n")
        sys.stdout.flush()
        if content:
            state.history.append({"role": "assistant", "content": content})
        return EXIT_OK

    # --- Non-TTY / Piped linear streaming path (no ANSI, no cursor codes) ---
    if not ctx.stdout_tty:
        reply_parts: list[str] = []
        try:
            timeout = httpx.Timeout(10.0, read=240.0)
            with (
                httpx.Client(timeout=timeout, headers=daemon_headers()) as client,
                client.stream("POST", f"{state.url}/v1/chat/completions", json=body) as resp,
            ):
                if resp.status_code >= 400:
                    err_body = resp.read().decode("utf-8", errors="replace").strip()
                    state.history.pop()
                    ctx.render_error(
                        t("chat.http_error", status=resp.status_code),
                        err_body[:300],
                        fix="Verifique `tico doctor` ou `tico setup`.",
                    )
                    return EXIT_UNAVAILABLE

                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if raw == "[DONE]":
                        break
                    with contextlib.suppress(json.JSONDecodeError):
                        chunk = json.loads(raw)
                        tok = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                        if isinstance(tok, str) and tok:
                            reply_parts.append(tok)
                            sys.stdout.write(tok)
                            sys.stdout.flush()
                if reply_parts and not reply_parts[-1].endswith("\n"):
                    sys.stdout.write("\n")
                    sys.stdout.flush()
        except httpx.HTTPError as exc:
            state.history.pop()
            ctx.render_error(
                t("chat.daemon_unavailable"),
                t("chat.connect_failed_plain", url=state.url, error=exc),
                fix="Execute `tico serve` em outro terminal.",
            )
            return EXIT_UNAVAILABLE

        if reply_parts:
            state.history.append({"role": "assistant", "content": "".join(reply_parts)})
        return EXIT_OK

    # --- Interactive TTY Rich Live Markdown + Telemetry path ---
    ctx.out.print()
    started = time.perf_counter()
    ttft_s: float | None = None
    provider = "roteando"
    used_model = state.model
    fallback = False
    rag_sources: list[dict[str, Any]] = []
    reply_parts = []
    interrupted = False

    class _Working:
        """A live phase indicator: what the turn is doing, not just that it runs.

        A single frozen "Working..." teaches the user nothing about whether to
        keep waiting. Naming the phase, and the detail under it, turns dead time
        into something readable: routing, waking the engine, then generating.

        `Live` re-renders a fixed object, so the elapsed time has to be computed
        inside `__rich__`; otherwise the clock freezes exactly while the HTTP
        stream blocks, which reads as a hang.
        """

        frames = ("▌", "▀", "▐", "▄") if ctx.utf8 else ("|", "-", "|", "-")

        def __init__(self) -> None:
            self.label = "Conectando ao daemon"
            self.detail = f"{state.url}"
            self.tokens = 0
            self.since = time.perf_counter()
            # Phases that are over still matter: Live erases itself, so without
            # a trail the user sees nothing between the question and the answer
            # and cannot tell what the wait was spent on.
            self.trail: list[tuple[str, float]] = []

        def set(self, label: str, detail: str = "") -> None:
            now = time.perf_counter()
            self.trail.append((self.label, now - self.since))
            self.since = now
            self.label = label
            self.detail = detail

        def finish(self) -> list[tuple[str, float]]:
            self.trail.append((self.label, time.perf_counter() - self.since))
            # A phase that flew past is not worth a line of the transcript.
            return [(name, secs) for name, secs in self.trail if secs >= 0.4]

        def __rich__(self) -> Any:
            elapsed = time.perf_counter() - started
            frame = self.frames[int(elapsed * 4) % len(self.frames)]

            head = Text.from_markup(
                f"[strong]{self.label}[/strong][muted]… ({elapsed:.1f}s"
                + (f" {ctx.sym.bullet} ~{self.tokens} tok" if self.tokens else "")
                + ")[/muted]"
            )
            rows: list[Any] = [head]
            if self.detail:
                rows.append(
                    Text.from_markup(f"[muted]{ctx.sym.bot} {self.detail}[/muted]")
                )
            return ctx.flow_block(Group(*rows), marker=frame, marker_style="accent")

    def _meta_parts(text: str) -> list[str]:
        elapsed = max(0.001, time.perf_counter() - started)
        gen_window = max(0.05, elapsed - (ttft_s or 0.0))
        est_tok = _estimate_tokens(text)

        parts = [_engine_label(ctx, provider, used_model, fallback)]
        parts.append(f"{elapsed:.1f}s")
        # Latency and throughput are diagnostics, not reading material: they earn
        # their place only when the user asked to see the machinery.
        if ctx.verbose:
            if ttft_s is not None:
                parts.append(f"TTFT {ttft_s:.2f}s")
            if est_tok > 0 and ttft_s is not None:
                parts.append(f"~{est_tok / gen_window:.1f} tok/s")
                parts.append(f"~{est_tok} tok")
        if interrupted:
            parts.append(f'{ctx.sym.warn} {t("chat.interrupted")}')
        return parts

    def _build_answer(text: str, done: bool = False) -> Any:
        """Step 3: the reply flows in the column, marked only at the margin.

        When the turn is done the telemetry joins the same renderable, so Live
        draws the whole turn at once. Printing it afterwards let it land on the
        last line of the answer, because Live leaves the cursor there.
        """
        block = ctx.flow_block(
            Markdown(text) if text else Text("..."),
            marker=ctx.sym.dot,
            marker_style=_engine_style(provider, fallback),
        )
        if not done:
            return block

        rows: list[Any] = [block]
        sep = f" {ctx.sym.bullet} "

        # The status line already names the engine, so repeating it under every
        # answer is noise. Spend the line only when the turn deviates from the
        # expected case: another provider, a fallback, an interruption, or a
        # wait long enough that the user wonders what happened.
        elapsed = time.perf_counter() - started
        notable = (
            ctx.verbose
            or fallback
            or interrupted
            or provider != "local"
            or elapsed >= 10.0
        )
        if notable:
            rows.append(Text("  " + sep.join(_meta_parts(text)), style="meta"))
        if rag_sources:
            refs = sep.join(
                (
                    f"{src.get('title', 'doc')} #{int(src.get('chunk_index', 0)) + 1} "
                    f"({src.get('method', 'bm25')})"
                )
                for src in rag_sources[:4]
            )
            rows.append(Text(f"  {ctx.sym.step} fontes: {refs}", style="meta"))
        return Group(*rows)

    try:
        timeout = httpx.Timeout(10.0, read=240.0)
        work = _Working()
        with Live(
            work,
            console=ctx.out,
            refresh_per_second=12,
            transient=True,
        ) as live:
            try:
                with (
                    httpx.Client(timeout=timeout, headers=daemon_headers()) as client,
                    client.stream("POST", f"{state.url}/v1/chat/completions", json=body) as resp,
                ):
                    if resp.status_code >= 400:
                        err_raw = resp.read().decode("utf-8", errors="replace").strip()
                        live.stop()
                        state.history.pop()
                        ctx.render_error(
                            t("chat.generation_failed", status=resp.status_code),
                            err_raw[:320],
                            details=[
                                t("chat.current_mode", mode=state.mode),
                                t("chat.requested_model", model=state.model),
                            ],
                            fix=t("chat.load_local_hint"),
                        )
                        return EXIT_UNAVAILABLE

                    provider = resp.headers.get("X-Tico-Provider", provider)
                    used_model = resp.headers.get("X-Tico-Model", used_model)
                    fallback = resp.headers.get("X-Tico-Fallback") == "true"
                    thinking_parts: list[str] = []

                    work.set(
                        f"Roteando ({state.mode})",
                        f"escolhendo motor {ctx.sym.bullet} Ctrl+C interrompe",
                    )

                    for line in resp.iter_lines():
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
                            if ttft_s is None:
                                verb = "Carregando modelo" if provider == "local" else "Consultando"
                                work.set(
                                    f"{verb} {used_model}",
                                    f"{provider} {ctx.sym.bullet} Ctrl+C interrompe",
                                )
                                live.update(work)
                        if isinstance(chunk.get("rag_sources"), list):
                            rag_sources = chunk["rag_sources"]
                            if rag_sources and ttft_s is None:
                                work.set(
                                    "Consultando documentos",
                                    f"{len(rag_sources)} trecho(s) recuperado(s)",
                                )
                                live.update(work)

                        delta = (chunk.get("choices") or [{}])[0].get("delta") or {}
                        thought = delta.get("reasoning_content")
                        if isinstance(thought, str) and thought:
                            thinking_parts.append(thought)
                            if ttft_s is None:
                                thought_all = "".join(thinking_parts)
                                preview = thought_all.strip().splitlines()[-1][:60]
                                subtitle = f"{len(thought_all)} chars {ctx.sym.bullet} {preview}"
                                work.set("Raciocinando", subtitle)
                                live.update(work)
                        tok = delta.get("content")
                        if isinstance(tok, str) and tok:
                            if ttft_s is None:
                                ttft_s = time.perf_counter() - started
                            reply_parts.append(tok)
                            live.update(_build_answer("".join(reply_parts)))
            except KeyboardInterrupt:
                interrupted = True
    except httpx.HTTPError as exc:
        state.history.pop()
        ctx.render_error(
            t("chat.connection_lost"),
            describe(exc),
            details=[f"Endpoint: {state.url}"],
            fix="Verifique se `tico serve` continua em execucao.",
        )
        return EXIT_UNAVAILABLE

    full_reply = "".join(reply_parts)
    full_thinking = "".join(thinking_parts).strip() if "thinking_parts" in locals() else ""

    done_phases = work.finish()
    if full_thinking:
        first_line = next((ln.strip() for ln in full_thinking.splitlines() if ln.strip()), "")
        snippet = first_line[:90] + ("…" if len(first_line) > 90 else "")
        ctx.out.print(
            ctx.flow_block(
                Text.from_markup(
                    f"[muted]Raciocinio ({len(full_thinking)} chars): {snippet}[/muted]"
                )
            )
        )
    if done_phases:
        ctx.out.print(
            ctx.flow_block(
                Group(
                    *(
                        Text.from_markup(f"[muted]{name} {secs:.1f}s[/muted]")
                        for name, secs in done_phases
                    )
                ),
                marker=ctx.sym.step,
                marker_style="muted",
            )
        )
    ctx.out.print(_build_answer(full_reply, done=True))
    ctx.out.print()
    if full_reply:
        state.history.append({"role": "assistant", "content": full_reply})
    elif interrupted:
        state.history.pop()
    return EXIT_OK


def _light_table(ctx: CLIContext, headers: list[tuple[str, str]]) -> Table:
    """Kept as a thin alias so the chat reads the same as the rest of the CLI."""
    return ctx.light_table(headers)


SLASH_USAGE: dict[str, str] = {
    "/mode": "/mode [local|auto|cloud_free]",
    "/model": "/model [id|auto]",
    "/rag": "/rag [on|off|add <caminho>|list]",
    "/new": "/new [titulo]",
    "/load": "/load <numero>",
}


def _print_slash_help(ctx: CLIContext) -> None:
    ctx.section(t("chat.commands"))
    tbl = _light_table(ctx, [("", "left"), ("", "left")])
    for cmd, desc in SLASH_COMMANDS.items():
        tbl.add_row(f"[accent]{SLASH_USAGE.get(cmd, cmd)}[/accent]", desc)
    ctx.out.print(tbl)
    ctx.hint(
        f"@ completa caminhos {ctx.sym.bullet} {chr(92)} continua a linha "
        f"{ctx.sym.bullet} {chr(8593)}/{chr(8595)} navega o historico",
        indent=0,
    )
    ctx.out.print()


def handle_slash_command(
    raw_cmd: str,
    ctx: CLIContext,
    state: ChatSessionState,
) -> bool:
    """Process an interactive `/` command. Returns False if the session should exit."""
    parts = raw_cmd.strip().split(maxsplit=2)
    cmd = parts[0].lower()

    if cmd in {"/sair", "/exit", "/quit", "/q"}:
        return False

    if cmd in {"/help", "/?", "/ajuda"}:
        _print_slash_help(ctx)
        return True

    if cmd == "/clear":
        ctx.out.clear()
        _render_session_header(ctx, state)
        return True

    if cmd == "/status":
        st = _fetch_status_safe(state.url)
        if not st:
            ctx.render_error(
                "Daemon Indisponivel",
                f"Sem resposta em {state.url}.",
                fix="Rode `tico serve` em outro terminal.",
            )
            return True
        hw = st["hardware"]
        rt = st["local_runtime"]
        rt_badge = (
            ctx.status_badge("ok", f"{rt['model_id']} ({rt['rss_mb']:.0f} MB RSS)")
            if rt["state"] == "ready"
            else ctx.status_badge("idle", rt["state"])
        )
        prov_summary = "  ".join(
            ctx.status_badge(
                "ok" if p["available"] else ("warn" if p["configured"] else "idle"),
                f"{p['name']}"
                + (f" ({p['cooldown_remaining_s']:.0f}s)" if p["cooldown_remaining_s"] > 0 else ""),
            )
            for p in st.get("providers", [])
        )
        ctx.kv_panel(
            "Status da Sessao",
            [
                ("Hardware", f"{hw['cpu_brand']} ({hw['best_backend']} / tier {hw['tier']})"),
                (
                    "RAM",
                    t(
                        "chat.ram_line",
                        free=f"{hw['ram_available_gb']:.1f}",
                        total=f"{hw['ram_total_gb']:.1f}",
                        safe=f"{hw['safe_ram_budget_gb']:.1f}",
                    ),
                ),
                (t("chat.local_engine"), rt_badge),
                ("Provedores", prov_summary),
                (t("chat.mode_target"), f"{state.mode} / {state.model}"),
            ],
        )
        return True

    if cmd == "/mode":
        if len(parts) < 2:
            ctx.out.print(
                t("chat.mode_now", mode=state.mode)
            )
            return True
        candidate = parts[1].lower()
        if candidate not in {"local", "auto", "cloud_free"}:
            ctx.render_error(
                t("chat.invalid_mode"),
                t("chat.value_unknown", value=candidate),
                fix=t("chat.mode_usage"),
            )
            return True
        state.mode = candidate  # type: ignore[assignment]
        with contextlib.suppress(Exception):
            httpx.patch(
                f"{state.url}/api/config",
                json={"routing_mode": candidate},
                headers=daemon_headers(),
                timeout=3.0,
            )
        ctx.out.print(ctx.status_badge("ok", t("chat.mode_changed", mode=candidate)))
        return True

    if cmd == "/model":
        if len(parts) < 2:
            try:
                cat = httpx.get(f"{state.url}/api/catalog", timeout=4.0).json()
            except Exception as exc:
                ctx.render_error(t("chat.catalog_error"), describe(exc))
                return True
            ctx.section(t("chat.models"))
            tbl = _light_table(
                ctx,
                [("modelo", "left"), ("tam.", "right"), ("memoria", "left"), ("disco", "left")],
            )
            for item in cat.get("items", []):
                m = item["model"]
                if m.get("role") == "embedding":
                    continue
                p = item["plan"]
                rec_mark = " *" if item.get("recommended") else ""
                safe_str = (
                    ctx.status_badge("ok", "Seguro")
                    if p["fits_safely"]
                    else ctx.status_badge("warn", "Swap")
                )
                dl_str = (
                    ctx.status_badge("ok", "Baixado")
                    if item.get("downloaded")
                    else f"[muted]{ctx.sym.idle} baixar[/muted]"
                )
                tbl.add_row(
                    f"[accent]{m['id']}[/accent]{rec_mark}",
                    f"{m['size_gb']:.2f} GB",
                    safe_str,
                    dl_str,
                )
            ctx.out.print(tbl)
            ctx.hint(
                f"* recomendado {ctx.sym.bullet} /model <id> carrega "
                f"{ctx.sym.bullet} /model auto deixa o roteador decidir",
                indent=0,
            )
            return True

        target_model = parts[1].strip()
        if target_model == "auto":
            state.model = "auto"
            ctx.out.print(ctx.status_badge("ok", t("chat.model_back_to_auto")))
            return True

        try:
            status_msg = (
                f"[accent]Carregando {target_model} no llama-server "
                "(baixa se necessario)...[/accent]"
            )
            with ctx.out.status(status_msg, spinner="dots"):
                resp = httpx.post(
                    f"{state.url}/api/local/start",
                    json={"model_id": target_model, "auto_download": True},
                    timeout=httpx.Timeout(10.0, read=600.0),
                )
            if resp.status_code >= 400:
                ctx.render_error(
                    t("chat.model_load_failed"),
                    resp.text.strip()[:260],
                    fix=t("chat.valid_ids_hint"),
                )
                return True
            state.model = target_model
            rt_data = resp.json()
            ctx.out.print(
                ctx.status_badge(
                    "ok",
                    t(
                        "chat.model_active",
                        model=rt_data.get("model_id", target_model),
                        rss=f"{rt_data.get('rss_mb', 0):.0f}",
                    ),
                )
            )
        except Exception as exc:
            ctx.render_error(t("chat.model_start_error"), describe(exc))
        return True

    if cmd == "/stop":
        try:
            httpx.post(f"{state.url}/api/local/stop", timeout=8.0)
            ctx.out.print(ctx.status_badge("ok", t("chat.engine_stopped")))
        except Exception as exc:
            ctx.render_error(t("chat.stop_error"), describe(exc))
        return True

    if cmd == "/rag":
        sub = parts[1].lower() if len(parts) >= 2 else ""
        if sub in {"on", "1", "true"}:
            state.use_rag = True
            ctx.out.print(ctx.status_badge("ok", t("chat.rag_on")))
            return True
        if sub in {"off", "0", "false"}:
            state.use_rag = False
            ctx.out.print(ctx.status_badge("idle", t("chat.rag_off")))
            return True
        if sub == "list":
            try:
                docs = httpx.get(f"{state.url}/api/rag/documents", timeout=4.0).json()
            except Exception as exc:
                ctx.render_error(t("chat.docs_error"), describe(exc))
                return True
            if not isinstance(docs, list):
                ctx.render_error(
                    t("chat.unexpected_response"),
                    str(docs)[:240],
                    fix=t("chat.doctor_hint"),
                )
                return True
            if not docs:
                ctx.out.print(t("chat.no_docs"))
                return True
            ctx.section("Documentos indexados")
            tbl = _light_table(ctx, [("", "left"), ("", "left"), ("", "right")])
            for d in docs:
                tbl.add_row(
                    f"[accent]#{d['id']}[/accent]",
                    f"{d['title']}",
                    f"[muted]{d['chunk_count']} trechos[/muted]",
                )
            ctx.out.print(tbl)
            ctx.hint(f"/rag add <caminho> indexa mais {ctx.sym.bullet} /rag off desliga", indent=0)
            ctx.out.print()
            return True
        if sub == "add" and len(parts) >= 3:
            target_path = parts[2].strip().strip('"')
            try:
                with ctx.out.status(f"[accent]Indexando {target_path}...[/accent]", spinner="dots"):
                    resp = httpx.post(
                        f"{state.url}/api/rag/ingest/path",
                        json={"path": target_path, "recursive": True},
                        timeout=60.0,
                    )
                if resp.status_code >= 400:
                    ctx.render_error(
                        t("chat.index_failed"),
                        resp.text.strip()[:240],
                        fix="Verifique se o caminho do arquivo/pasta existe.",
                    )
                    return True
                count = resp.json().get("ingested", 0)
                state.use_rag = True
                ctx.out.print(
                    ctx.status_badge("ok", f"{count} arquivo(s) indexado(s) e RAG ativado!")
                )
            except Exception as exc:
                ctx.render_error(t("chat.rag_error"), describe(exc))
            return True

        state.use_rag = not state.use_rag
        label = "RAG ativado" if state.use_rag else "RAG desativado"
        ctx.out.print(
            f"{ctx.status_badge('ok' if state.use_rag else 'idle', label)} "
            f"[muted](dica: `/rag add <caminho>` ou `/rag list`)[/muted]"
        )
        return True

    if cmd == "/new":
        title = parts[1].strip() if len(parts) >= 2 else "Nova conversa"
        if len(parts) == 3:
            title = f"{parts[1]} {parts[2]}".strip()
        try:
            conv = httpx.post(
                f"{state.url}/api/conversations",
                json={"title": title},
                timeout=4.0,
            ).json()
            state.conversation_id = conv["id"]
            state.history.clear()
            ctx.out.print(ctx.status_badge("ok", f"Nova conversa iniciada: {conv['title']}"))
        except Exception as exc:
            ctx.render_error(t("chat.conv_create_error"), describe(exc))
        return True

    if cmd == "/history":
        try:
            convs = httpx.get(f"{state.url}/api/conversations", timeout=4.0).json()
        except Exception as exc:
            ctx.render_error(t("chat.history_error"), describe(exc))
            return True
        if not isinstance(convs, list):
            ctx.render_error(
                "Resposta Inesperada do Daemon",
                str(convs)[:240],
                fix="Rode `tico doctor` para checar o daemon.",
            )
            return True
        state.recent_conversations = convs
        if not convs:
            ctx.out.print(t("chat.no_conversations"))
            return True
        ctx.section("Conversas recentes")
        tbl = _light_table(ctx, [("", "left"), ("", "left"), ("", "left"), ("", "right")])
        for i, c in enumerate(convs[:10], start=1):
            is_active = c["id"] == state.conversation_id
            tbl.add_row(
                f"[ok]{ctx.sym.active}[/ok]" if is_active else " ",
                f"[accent]#{i}[/accent]",
                c["title"],
                f"[muted]{c['message_count']} msgs[/muted]",
            )
        ctx.out.print(tbl)
        ctx.hint(t("chat.load_hint"), indent=0)
        ctx.out.print()
        return True

    if cmd == "/load" and len(parts) >= 2:
        sel = parts[1].strip().lstrip("#")
        conv_id = sel
        if sel.isdigit() and state.recent_conversations:
            idx = int(sel) - 1
            if 0 <= idx < len(state.recent_conversations):
                conv_id = state.recent_conversations[idx]["id"]
        try:
            msgs = httpx.get(
                f"{state.url}/api/conversations/{conv_id}/messages", timeout=4.0
            ).json()
            if isinstance(msgs, dict) and "detail" in msgs:
                ctx.render_error(
                    t("chat.conv_not_found"), str(msgs["detail"]), fix="Rode `/history`."
                )
                return True
            state.conversation_id = conv_id
            state.history = [
                {"role": m["role"], "content": m["content"]}
                for m in msgs
                if m.get("role") in {"user", "assistant", "system"}
            ]
            ctx.out.print(
                ctx.status_badge("ok", t("chat.conv_resumed", count=len(state.history)))
            )
        except Exception as exc:
            ctx.render_error(
                t("chat.conv_load_error"), describe(exc), fix="Rode `/history` primeiro."
            )
        return True

    ctx.render_warning(t("chat.unknown_command", cmd=cmd), fix=t("chat.help_hint"))
    return True


SLASH_COMMANDS: dict[str, str] = {
    "/help": "Mostra os comandos disponiveis",
    "/status": t("chat.help.status"),
    "/mode": t("chat.help.mode"),
    "/model": "Lista o catalogo ou carrega um GGUF",
    "/rag": "on | off | add <caminho> | list",
    "/new": t("chat.help.new"),
    "/history": "Lista conversas recentes",
    "/load": t("chat.help.load"),
    "/stop": t("chat.help.stop"),
    "/clear": "Limpa a tela",
    "/sair": "Encerra o chat (Ctrl+D)",
}


class _ChatCompleter(Completer):
    """Completes `/commands` at line start and `@paths` anywhere (agy-style)."""

    def __init__(self) -> None:
        self._paths = PathCompleter(expanduser=True)

    def get_completions(self, document: Any, complete_event: Any) -> Any:
        text = document.text_before_cursor

        at_index = text.rfind("@")
        if at_index != -1 and " " not in text[at_index + 1 :]:
            sub = Document(text[at_index + 1 :], len(text) - at_index - 1)
            yield from self._paths.get_completions(sub, complete_event)
            return

        if text.startswith("/") and "\n" not in text:
            word = text.split(" ")[0]
            if " " in text:
                return
            for cmd, desc in SLASH_COMMANDS.items():
                if cmd.startswith(word):
                    yield Completion(
                        cmd,
                        start_position=-len(word),
                        display=cmd,
                        display_meta=desc,
                    )


PROMPT_STYLE = PTStyle.from_dict(
    {
        "prompt.rule": "ansibrightblack",
        "prompt.caret": "ansicyan bold",
        "prompt.cont": "ansibrightblack",
        "status.label": "ansibrightblack",
        "status.value": "ansiwhite",
        "status.accent": "ansicyan bold",
        "status.ok": "ansigreen",
        "status.warn": "ansiyellow",
        "status.err": "ansired bold",
        "completion-menu.completion": "bg:ansiblack ansiwhite",
        "completion-menu.completion.current": "bg:ansicyan ansiblack",
        "completion-menu.meta.completion": "bg:ansiblack ansibrightblack",
    }
)

_STATUS_CLASS = {
    "accent.bold": "class:status.accent",
    "ok": "class:status.ok",
    "warn": "class:status.warn",
    "err": "class:status.err",
    "muted": "class:status.label",
    "strong": "class:status.value",
}


def _build_prompt_session(ctx: CLIContext) -> Any:
    """Create the prompt_toolkit session, or None when a plain fallback is needed."""
    if not ctx.stdout_tty:
        return None
    try:
        history_path = default_data_dir() / "chat_history"
        history_path.parent.mkdir(parents=True, exist_ok=True)
        history: Any = FileHistory(str(history_path))
    except Exception:
        history = InMemoryHistory()

    try:
        return PromptSession(
            history=history,
            completer=_ChatCompleter(),
            complete_while_typing=True,
            auto_suggest=AutoSuggestFromHistory(),
            style=PROMPT_STYLE,
            multiline=False,
            enable_history_search=True,
            reserve_space_for_menu=0,
            # The composer redraws itself on every keystroke and is erased on
            # submit, so the rule and the toolbar stay pinned to the input
            # instead of piling up once per turn in the scrollback.
            erase_when_done=True,
        )
    except Exception:
        return None


def _read_interactive_input(ctx: CLIContext, state: ChatSessionState) -> str | None:
    """Read one turn, then echo it into the transcript ourselves.

    The composer is chrome: a rule above it and the status line below mark it as
    the one part of the screen that does not scroll. Because it erases itself on
    submit, what lands in the transcript is the echo written here - one line per
    turn, with no stack of leftover rules.
    """
    session = state.prompt_session
    lines: list[str] = []

    def _message() -> Any:
        """Status line, rule and caret, redrawn together on every keystroke.

        prompt_toolkit pins its own bottom_toolbar to the bottom of the screen,
        which leaves a band of blank rows between the input and the state when
        the session is not full-screen. Folding the strip into the prompt keeps
        the two glued together whatever the terminal height is.
        """
        width = max(20, ctx.out.width or 80)
        fragments: list[tuple[str, str]] = []
        for index, item in enumerate(_status_fields(ctx, state)):
            if index:
                fragments.append(("class:status.label", f" {ctx.sym.bullet} "))
            if item.label:
                fragments.append(("class:status.label", f"{item.label} "))
            fragments.append(
                (_STATUS_CLASS.get(item.style, "class:status.value"), item.value)
            )
        fragments.append(("", "\n"))
        fragments.append(("class:prompt.rule", ctx.sym.sep * width + "\n"))
        fragments.append(("class:prompt.caret", f"{ctx.sym.caret} "))
        return fragments

    while True:
        first = not lines
        if session is not None:
            caret: Any = _message() if first else [("class:prompt.cont", f"{ctx.sym.bar} ")]
            line = session.prompt(caret)
        else:
            prefix = (
                f"[accent.bold]{ctx.sym.caret}[/accent.bold] "
                if first
                else f"[muted]{ctx.sym.bar}[/muted] "
            )
            line = ctx.out.input(prefix)

        if line.endswith("\\"):
            lines.append(line[:-1])
            continue
        lines.append(line)
        break

    text = "\n".join(lines).strip()
    if text and session is not None and ctx.stdout_tty:
        echo = text.splitlines()[0]
        if len(text.splitlines()) > 1:
            echo += f" {ctx.sym.bullet} (+{len(text.splitlines()) - 1} linhas)"
        ctx.out.print(f"[accent.bold]{ctx.sym.caret}[/accent.bold] [user]{echo}[/user]")
    return text


def run_chat_command(
    ctx: CLIContext,
    prompt: str | None,
    url: str,
    model: str,
    routing_mode: RoutingMode | None,
    use_rag: bool,
    auto_start_daemon: bool = True,
    inline_mode: bool = False,
) -> int:
    """Entrypoint for `tico chat`: handles piped stdin, one-shot, --json, and REPL."""
    # Capture piped stdin if present (e.g. `Get-Content doc.md | tico chat "Resuma"`)
    piped_stdin = ""
    if not sys.stdin.isatty():
        with contextlib.suppress(Exception):
            piped_stdin = sys.stdin.read().strip()

    if piped_stdin and prompt:
        effective_prompt: str | None = f"{prompt}\n\n---\n\n{piped_stdin}"
    elif piped_stdin and not prompt:
        effective_prompt = piped_stdin
    else:
        effective_prompt = prompt

    if not effective_prompt and not sys.stdin.isatty():
        ctx.render_error(
            t("chat.no_prompt"),
            t("chat.stdin_empty"),
            fix='Passe um prompt: `tico chat "Sua pergunta"`',
        )
        return EXIT_USAGE

    daemon = ManagedDaemonProcess(url, ctx, auto_start=auto_start_daemon)
    with cursor_guard(ctx):
        try:
            if not daemon.ensure_running():
                ctx.render_error(
                    t("chat.daemon_offline"),
                    t("chat.autostart_failed", url=url),
                    details=[t("chat.port_hint")],
                    fix=t("chat.serve_hint"),
                )
                return EXIT_UNAVAILABLE

            state = ChatSessionState(
                url=url.rstrip("/"),
                model=model,
                mode=routing_mode or "auto",
                use_rag=use_rag,
            )

            # One-shot mode (script, pipe, or CLI argument)
            if effective_prompt is not None:
                return execute_single_turn(ctx, state, effective_prompt)

            # Default interactive mode: hybrid Claude Code x OpenCode Textual TUI
            if (
                not inline_mode
                and ctx.stdout_tty
                and sys.stdin.isatty()
                and os.environ.get("TERM", "").lower() != "dumb"
            ):
                from tico_llm.cli.tui_app import TicoTuiApp

                tui = TicoTuiApp(
                    daemon_url=state.url,
                    initial_model=model,
                    initial_mode=routing_mode or "auto",
                    use_rag=use_rag,
                )
                exit_val = tui.run()
                return int(exit_val) if isinstance(exit_val, int) else EXIT_OK

            # Interactive REPL: create SQLite conversation automatically
            with contextlib.suppress(Exception):
                conv = httpx.post(
                    f"{state.url}/api/conversations",
                    json={"title": "Sessao Terminal"},
                    timeout=2.5,
                ).json()
                state.conversation_id = conv.get("id")

            state.prompt_session = _build_prompt_session(ctx)
            _render_session_header(ctx, state)

            while True:
                try:
                    user_text = _read_interactive_input(ctx, state)
                except EOFError:
                    ctx.out.print("\n[muted]Sessao encerrada.[/muted]")
                    break
                except KeyboardInterrupt:
                    ctx.out.print(
                        t("chat.exit_hint")
                    )
                    continue

                if not user_text:
                    continue
                if user_text.startswith("/"):
                    if not handle_slash_command(user_text, ctx, state):
                        ctx.out.print("[muted]Ate logo![/muted]")
                        break
                    continue

                execute_single_turn(ctx, state, user_text)

            return EXIT_OK
        finally:
            daemon.stop()
