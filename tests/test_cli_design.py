"""Quality Gate tests verifying the `beautiful-cli-design` contract across Tico CLI."""

from __future__ import annotations

import io
import json
from pathlib import Path

from rich.console import Console
from typer.testing import CliRunner

from tico_llm.cli.chat_ui import ChatSessionState, handle_slash_command
from tico_llm.cli.i18n import t
from tico_llm.cli.main import app as cli_app
from tico_llm.cli.theme import (
    EXIT_NOT_FOUND,
    EXIT_UNAVAILABLE,
    EXIT_USAGE,
    SEMANTIC_THEME,
    CLIContext,
)


def test_no_color_and_term_dumb_suppress_ansi(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TICO_DATA_DIR", str(tmp_path))
    runner = CliRunner()

    res_no_color = runner.invoke(
        cli_app,
        ["--color", "auto", "doctor"],
        env={"NO_COLOR": "1", "TICO_DATA_DIR": str(tmp_path)},
    )
    assert res_no_color.exit_code == 0
    assert "\x1b[" not in res_no_color.stdout

    res_dumb = runner.invoke(
        cli_app, ["catalog"], env={"TERM": "dumb", "TICO_DATA_DIR": str(tmp_path)}
    )
    assert res_dumb.exit_code == 0
    assert "\x1b[" not in res_dumb.stdout
    # Non-TTY catalog prints clean TSV lines with explicit SAFE / SWAP_RISK labels
    assert "SAFE" in res_dumb.stdout or "SWAP_RISK" in res_dumb.stdout


def test_machine_readable_json_modes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TICO_DATA_DIR", str(tmp_path))
    runner = CliRunner()

    ver = json.loads(runner.invoke(cli_app, ["version", "--json"]).stdout)
    assert ver["name"] == "tico"

    doc = json.loads(runner.invoke(cli_app, ["doctor", "--json"]).stdout)
    assert "hardware" in doc and "recommended" in doc

    cat = json.loads(runner.invoke(cli_app, ["catalog", "--json"]).stdout)
    assert len(cat["items"]) >= 8

    sample = tmp_path / "cjk_emoji.md"
    sample.write_text("Suporte Unicode 日本語モデル 🚀 com busca BM25 local.", encoding="utf-8")
    assert runner.invoke(cli_app, ["rag", "add", str(sample)]).exit_code == 0

    docs_json = json.loads(runner.invoke(cli_app, ["rag", "list", "--json"]).stdout)
    assert len(docs_json) == 1
    assert docs_json[0]["title"] == "cjk_emoji.md"

    hits_json = json.loads(runner.invoke(cli_app, ["rag", "search", "BM25", "--json"]).stdout)
    assert len(hits_json) == 1


def test_errors_go_to_stderr_with_distinct_exit_codes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TICO_DATA_DIR", str(tmp_path))
    runner = CliRunner()

    # Usage error (unknown model ID) -> EXIT_USAGE (2)
    r_usage = runner.invoke(cli_app, ["pull", "modelo-inexistente-xyz"])
    assert r_usage.exit_code == EXIT_USAGE
    assert r_usage.stdout == ""
    assert "tico catalog" in r_usage.stderr

    # Not found error -> EXIT_NOT_FOUND (3)
    r_nf = runner.invoke(cli_app, ["rag", "add", str(tmp_path / "arquivo_fantasma.md")])
    assert r_nf.exit_code == EXIT_NOT_FOUND
    assert r_nf.stdout == ""
    assert "arquivo_fantasma.md" in r_nf.stderr

    # Unavailable daemon -> EXIT_UNAVAILABLE (4)
    r_unavail = runner.invoke(
        cli_app,
        ["chat", "Ola", "--url", "http://127.0.0.1:19998", "--no-autostart"],
    )
    assert r_unavail.exit_code == EXIT_UNAVAILABLE
    assert r_unavail.stdout == ""
    assert "tico serve" in r_unavail.stderr


def test_width_responsiveness_40_80_120_and_unicode_safety() -> None:
    rows = [
        ("Modelo", "Qwen 2.5 日本語 🚀"),
        ("Memoria", "2.10 GB / 8.00 GB"),
    ]
    for width in (40, 80, 120):
        buf = io.StringIO()
        ctx = CLIContext(color="never", width_override=width)
        ctx.stdout_tty = True
        ctx.out = Console(
            file=buf,
            theme=SEMANTIC_THEME,
            no_color=True,
            force_terminal=False,
            width=width,
        )
        ctx.kv_panel("Teste Largura", rows)
        rendered = buf.getvalue()
        assert "Teste Largura" in rendered
        assert "Qwen 2.5" in rendered
        for line in rendered.splitlines():
            # Ensure no line wildly overflows requested width
            assert len(line) <= width + 4


def test_interactive_slash_commands() -> None:
    buf_out = io.StringIO()
    buf_err = io.StringIO()
    ctx = CLIContext(color="never", width_override=80)
    ctx.out = Console(file=buf_out, theme=SEMANTIC_THEME, no_color=True, width=80)
    ctx.err = Console(file=buf_err, theme=SEMANTIC_THEME, no_color=True, width=80)

    state = ChatSessionState(url="http://127.0.0.1:19998", mode="auto", use_rag=False)

    assert handle_slash_command("/help", ctx, state) is True
    assert "/mode" in buf_out.getvalue()

    assert handle_slash_command("/rag on", ctx, state) is True
    assert state.use_rag is True

    assert handle_slash_command("/mode local", ctx, state) is True
    assert state.mode == "local"

    assert handle_slash_command("/mode invalido", ctx, state) is True
    assert state.mode == "local"
    assert t("chat.invalid_mode") in buf_err.getvalue()  # locale-independent

    assert handle_slash_command("/sair", ctx, state) is False


def _tty_ctx(width: int = 80) -> tuple[CLIContext, io.StringIO, io.StringIO]:
    """A CLIContext wired to buffers but believing it talks to a terminal."""
    buf_out, buf_err = io.StringIO(), io.StringIO()
    ctx = CLIContext(color="never", width_override=width)
    ctx.stdout_tty = True
    ctx.stderr_tty = True
    ctx.out = Console(file=buf_out, theme=SEMANTIC_THEME, no_color=True, width=width)
    ctx.err = Console(file=buf_err, theme=SEMANTIC_THEME, no_color=True, width=width)
    return ctx, buf_out, buf_err


def test_flow_block_uses_margin_marker_not_borders() -> None:
    ctx, buf_out, _ = _tty_ctx()
    ctx.out.print(ctx.flow_block("Resposta do modelo", marker=ctx.sym.dot))
    rendered = buf_out.getvalue()

    assert ctx.sym.dot in rendered
    # The conversation flow must never draw box art around the reply
    for box_char in ("┌", "└", "│", "+-", "|"):
        assert box_char not in rendered


def test_status_line_stays_on_a_single_line_at_every_width() -> None:
    from tico_llm.cli.chat_ui import ChatSessionState, print_status_line

    for width in (40, 80, 120):
        ctx, buf_out, _ = _tty_ctx(width)
        state = ChatSessionState(url="http://127.0.0.1:19998", model="auto", use_rag=True)
        state.local_label = "qwen2.5-1.5b-instruct-q4_k_m (1320 MB)"
        state.local_ready = True
        state.docs_count = 12
        print_status_line(ctx, state)

        lines = [line for line in buf_out.getvalue().splitlines() if line.strip()]
        assert len(lines) == 1
        assert len(lines[0]) <= width
        assert "modo" in lines[0]


def test_error_surface_is_inline_and_indented_on_stderr() -> None:
    ctx, buf_out, buf_err = _tty_ctx(72)
    ctx.render_error(
        "Daemon Indisponivel",
        "Sem resposta em http://127.0.0.1:8000.",
        details=["Modo atual: auto"],
        fix="Execute `tico serve` em outro terminal para inspecionar logs.",
    )
    rendered = buf_err.getvalue()

    assert buf_out.getvalue() == ""
    assert "Daemon Indisponivel" in rendered
    assert t("ui.how_to_fix") in rendered  # locale-independent: EN or pt-BR
    assert "┌" not in rendered and "└" not in rendered
    # Continuation lines of the remediation hint stay under the hanging indent
    body = [line for line in rendered.splitlines() if line.strip()][1:]
    assert all(line.startswith("  ") for line in body)


def test_slash_and_path_completion() -> None:
    from prompt_toolkit.document import Document

    from tico_llm.cli.chat_ui import SLASH_COMMANDS, _ChatCompleter

    completer = _ChatCompleter()
    slash = [c.text for c in completer.get_completions(Document("/mo", 3), None)]
    assert "/mode" in slash and "/model" in slash
    assert all(text in SLASH_COMMANDS for text in slash)

    # A plain sentence must not trigger the command menu
    assert list(completer.get_completions(Document("ola mundo", 9), None)) == []


def test_help_renders_without_box_art() -> None:
    from tico_llm.cli.chat_ui import _print_slash_help

    ctx, buf_out, _ = _tty_ctx()
    _print_slash_help(ctx)
    rendered = buf_out.getvalue()

    assert "/mode" in rendered and "/sair" in rendered
    for box_char in ("┌", "└", "├", "│"):
        assert box_char not in rendered


def test_commands_render_without_box_art_on_a_terminal(tmp_path: Path, monkeypatch) -> None:
    """catalog/doctor must speak the same flow language as the chat session."""
    import tico_llm.cli.theme as theme_mod

    monkeypatch.setenv("TICO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(theme_mod, "is_stream_tty", lambda stream: True)

    runner = CliRunner()
    for args in (["catalog"], ["doctor"]):
        res = runner.invoke(cli_app, args, env={"TICO_DATA_DIR": str(tmp_path)})
        assert res.exit_code == 0, res.stdout
        for box_char in ("┌", "┐", "└", "┘", "├", "│"):
            assert box_char not in res.stdout, f"{args} still draws {box_char}"


def test_wizard_steps_use_flow_markers() -> None:
    ctx, buf_out, _ = _tty_ctx()
    ctx.step_open("tico setup")
    ctx.step_info("Hardware detectado", "AMD Ryzen 7 (cuda)")
    ctx.step_done("Pronto!", next_steps=["tico chat"])
    rendered = buf_out.getvalue()

    assert ctx.sym.spark in rendered
    assert ctx.sym.ok in rendered
    assert ctx.sym.arrow in rendered
    for box_char in ("┌", "└", "│"):
        assert box_char not in rendered


def test_mascot_has_a_stable_silhouette_and_ascii_fallback() -> None:
    ctx, _, _ = _tty_ctx()
    poses = ["default", "blink", "look-left", "look-right", "thinking", "excited"]

    rows = [ctx.mascot(pose) for pose in poses]
    # Every pose is three rows of equal width: only the middle row may change
    assert all(len(r) == 3 for r in rows)
    assert len({len(line) for r in rows for line in r}) == 1
    assert len({(r[0], r[2]) for r in rows}) == 1, "silhouette must not change"
    assert len({r[1] for r in rows}) == len(poses), "each pose needs its own eye"

    # Unknown poses fall back instead of raising
    assert ctx.mascot("nao-existe") == ctx.mascot("default")

    ctx.utf8 = False
    ascii_art = ctx.mascot("default")
    assert all(line.isascii() for line in ascii_art)
    assert len(ascii_art) == 3


def test_rendered_output_has_no_trailing_padding() -> None:
    """Copy-paste is how people get an answer out of a chat TUI."""
    from rich.markdown import Markdown

    body = "O roteador escolhe o **motor** mais barato.\n\n- local primeiro\n- cloud depois"
    for width in (40, 80, 120):
        ctx, buf_out, _ = _tty_ctx(width)
        ctx.out.print(ctx.flow_block(Markdown(body), marker=ctx.sym.dot))
        offenders = [
            line for line in buf_out.getvalue().splitlines() if line != line.rstrip()
        ]
        assert not offenders, f"width {width} padded {len(offenders)} lines"


def test_status_line_drops_fields_instead_of_truncating() -> None:
    from tico_llm.cli.chat_ui import ChatSessionState, print_status_line

    def strip_at(width: int) -> str:
        ctx, buf_out, _ = _tty_ctx(width)
        state = ChatSessionState(url="x", model="qwen2.5-7b-q4", use_rag=True)
        state.local_ready = True
        state.local_label = "qwen2.5-3b-instruct-q4_k_m (2100 MB)"
        state.docs_count = 12
        state.ctx_limit = 8192
        state.history = [{"role": "user", "content": "x" * 420} for _ in range(55)]
        print_status_line(ctx, state)
        return buf_out.getvalue().rstrip("\n")

    narrow, wide = strip_at(36), strip_at(120)

    # Nothing wraps, nothing is cut mid-field, and the mode always survives
    for width, line in ((36, narrow), (120, wide)):
        assert "\n" not in line
        assert len(line) <= width
        assert "…" not in line
        assert "modo" in line

    # The wide strip is a superset: fields were dropped, not shortened away
    assert "qwen2.5-3b-instruct" in wide and "qwen2.5-3b-instruct" not in narrow
    assert "ctx" in narrow, "the context meter outranks the engine label"
    assert narrow.index("modo") == 0, "reading order survives the drops"


def test_context_meter_warns_before_the_window_fills() -> None:
    from tico_llm.cli.chat_ui import ChatSessionState, _context_field

    ctx, _, _ = _tty_ctx()
    state = ChatSessionState(url="x", ctx_limit=8192)

    assert _context_field(ctx, state) is None, "no history, nothing to report"

    def field_for(turns: int):
        state.history = [{"role": "user", "content": "x" * 420} for _ in range(turns)]
        return _context_field(ctx, state)

    calm, warning, critical = field_for(5), field_for(55), field_for(70)
    assert calm is not None and calm.style == "muted"
    assert warning is not None and warning.style == "warn"
    assert critical is not None and critical.style == "err"
    assert "%" in calm.value, "a raw token count is not actionable"


def test_slash_commands_survive_an_error_payload() -> None:
    """A daemon error returns a dict where a list is expected — never traceback."""
    import httpx

    from tico_llm.cli.chat_ui import ChatSessionState, handle_slash_command

    class _Resp:
        @staticmethod
        def json() -> dict[str, str]:
            return {"detail": "Not Found"}

    ctx, _, buf_err = _tty_ctx()
    state = ChatSessionState(url="http://127.0.0.1:19998")
    original = httpx.get
    httpx.get = lambda *a, **k: _Resp()  # type: ignore[assignment]
    try:
        assert handle_slash_command("/rag list", ctx, state) is True
        assert handle_slash_command("/history", ctx, state) is True
    finally:
        httpx.get = original  # type: ignore[assignment]

    assert "Resposta Inesperada" in buf_err.getvalue()


def test_markers_are_never_emoji_width() -> None:
    """Emoji-presentation glyphs render double-width and shove the text sideways.

    wcwidth reports 1 for them, so the only reliable guard is to keep the flow
    markers inside Block Elements and plain punctuation.
    """
    from tico_llm.cli.theme import UNICODE_SYMBOLS

    # Codepoints with Emoji_Presentation=Yes that are tempting as markers
    forbidden = {"\u23fa", "\u2b55", "\u26ab", "\u26aa", "\u2705", "\u274c", "\u2b1b"}
    markers = [
        UNICODE_SYMBOLS.dot,
        UNICODE_SYMBOLS.spark,
        UNICODE_SYMBOLS.caret,
        UNICODE_SYMBOLS.user,
        UNICODE_SYMBOLS.bullet,
    ]
    for glyph in markers:
        assert glyph not in forbidden, f"{glyph!r} renders double-width in terminals"
        assert len(glyph) == 1


def test_telemetry_only_appears_when_it_says_something_new() -> None:
    """The status line already names the engine; repeating it every turn is noise."""
    import re

    source = Path("tico_llm/cli/chat_ui.py").read_text(encoding="utf-8")
    block = source[source.index("notable = ("):source.index("if notable:")]
    for condition in ("ctx.verbose", "fallback", "interrupted", 'provider != "local"'):
        assert condition in block, f"{condition} should make a turn worth reporting"
    assert re.search(r"elapsed >= \d+", block), "a long wait is worth reporting too"


def test_welcome_header_shows_the_wordmark_without_drawing_a_box() -> None:
    """Four rows of two-column strokes, and no panel around them.

    The mascot was dropped from this header because one-column Block Elements
    fuse into a smudge in a terminal font. The wordmark answers that with
    stroke width, not by giving up the mark - so what this guards is the
    width, and the absence of box drawing that would turn a greeting into a
    dialog.
    """
    from tico_llm.cli import chat_ui as cu

    ctx, buf_out, _ = _tty_ctx()
    state = cu.ChatSessionState(url="http://127.0.0.1:19998", model="auto")
    state.local_label = "qwen2.5-3b-q4"
    cu._render_session_header(ctx, state)

    rendered = buf_out.getvalue()
    lines = [line for line in rendered.splitlines() if line.strip()]
    assert len(lines) == 4, lines
    assert "/help" in rendered
    for box_char in ("\u250c", "\u2514", "\u2502"):
        assert box_char not in rendered


def test_a_narrow_terminal_gets_the_line_instead_of_the_wordmark() -> None:
    """Wrapped block letters are noise; the facts outlive the decoration."""
    from tico_llm.cli import chat_ui as cu

    ctx, buf_out, _ = _tty_ctx()
    ctx.out.width = 40
    state = cu.ChatSessionState(url="http://127.0.0.1:19998", model="auto")
    state.local_label = "qwen2.5-3b-q4"
    cu._render_session_header(ctx, state)

    lines = [line for line in buf_out.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1, lines
    assert "Tico" in lines[0]
