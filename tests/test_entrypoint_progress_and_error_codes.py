"""Tests for the fixes found by walking through a first install.

Each test here corresponds to something a new user hit: `tico setup` looking
frozen, `tico` printing help instead of opening the chat, and an English
sentence inside a Portuguese panel.
"""

from __future__ import annotations

import sys
from typing import Any
from unittest.mock import patch

import typer.main
from rich.console import Console
from typer.testing import CliRunner

import tico_llm.cli.theme as theme_module
from tico_llm import __version__
from tico_llm.cli.main import DEFAULT_DAEMON_URL, app
from tico_llm.cli.theme import CLIContext, HonestDownloadProgress
from tico_llm.core.config import TicoSettings
from tico_llm.core.service import RUN_KEY, RUN_VALUE, build_plan


def test_bare_tico_opens_the_chat_instead_of_printing_help() -> None:
    """`tico` alone behaves like `claude` or `codex`: it starts the session."""
    with patch("tico_llm.cli.main.run_chat_command", return_value=0) as run:
        result = CliRunner().invoke(app, [])

    assert result.exit_code == 0
    assert run.called
    kwargs = run.call_args.kwargs
    assert kwargs["prompt"] is None
    assert kwargs["url"] == DEFAULT_DAEMON_URL
    assert kwargs["auto_start_daemon"] is True


def test_help_and_subcommands_still_work() -> None:
    """Opening the chat by default must not cost the user the command list."""
    runner = CliRunner()

    helped = runner.invoke(app, ["--help"])
    assert helped.exit_code == 0
    assert "setup" in helped.stdout
    assert "chat" in helped.stdout

    with patch("tico_llm.cli.main.run_chat_command", return_value=0) as run:
        versioned = runner.invoke(app, ["version"])
    assert versioned.exit_code == 0
    assert not run.called, "um subcomando nao pode cair no chat"


def _tty_ctx() -> CLIContext:
    ctx = CLIContext()
    ctx.out = Console(force_terminal=True, width=100)
    ctx.stdout_tty = True
    return ctx


def test_progress_advances_even_without_a_content_length() -> None:
    """A download with no declared size must still show bytes moving.

    The callback used to ignore every update whose ``total`` was not positive,
    so a server that omits content-length left the bar frozen at zero for the
    whole download. That is indistinguishable from a hang, and it is why
    `tico setup` looked stuck while it was in fact downloading at 28 MB/s.
    """
    ctx = _tty_ctx()
    with HonestDownloadProgress(ctx) as progress:
        task_id, callback = progress.run_task("Modelo de teste")

        callback(500_000_000, 0)
        assert progress._progress is not None
        task = progress._progress.tasks[task_id]
        assert task.completed == 500_000_000
        # No denominator means no honest percentage: the bar stays indeterminate.
        assert task.total is None

        callback(1_500_000_000, 0)
        assert progress._progress.tasks[task_id].completed == 1_500_000_000


def test_progress_uses_a_real_total_when_the_server_sends_one() -> None:
    ctx = _tty_ctx()
    with HonestDownloadProgress(ctx) as progress:
        task_id, callback = progress.run_task("Modelo de teste")
        callback(2_000_000_000, 9_000_000_000)

        assert progress._progress is not None
        task = progress._progress.tasks[task_id]
        assert task.total == 9_000_000_000
        assert task.completed == 2_000_000_000


def test_progress_without_a_terminal_reports_while_it_runs(monkeypatch) -> None:
    """Piped or logged output needs periodic lines, not just start and finish."""
    monkeypatch.setattr(theme_module, "_PLAIN_REPORT_SECONDS", 0.0)

    lines: list[str] = []
    ctx = CLIContext()
    ctx.stdout_tty = False
    monkeypatch.setattr(
        ctx, "log_line", lambda component, message, **kw: lines.append(message)
    )

    with HonestDownloadProgress(ctx) as progress:
        _, callback = progress.run_task("Modelo de teste")
        callback(1_000_000_000, 9_000_000_000)
        callback(4_000_000_000, 9_000_000_000)
        callback(9_000_000_000, 9_000_000_000)

    assert any("11%" in line for line in lines), lines
    assert any("44%" in line for line in lines), lines
    assert any("Concluido" in line for line in lines), lines
    # The completion line must not repeat if more callbacks arrive.
    assert sum("Concluido" in line for line in lines) == 1


def test_http_errors_carry_the_code_the_ui_translates() -> None:
    """The HTTP boundary must forward the error's code, not only English prose.

    ``tico_llm.core.errors`` writes machine-readable English on purpose and
    leaves wording to the presentation layer. While the boundary sent
    ``str(exc)`` alone, the desktop app had nothing to look up and rendered an
    English sentence inside a Portuguese panel.
    """
    from fastapi import HTTPException

    from tico_llm.core.errors import ModelNotDownloadedError
    from tico_llm.core.server import _http_error

    exc = ModelNotDownloadedError("qwen2.5-7b-q4 is not on disk")
    http = _http_error(409, exc)

    assert isinstance(http, HTTPException)
    assert http.status_code == 409
    assert http.detail == {
        "code": "model_not_downloaded",
        "message": "qwen2.5-7b-q4 is not on disk",
    }


def test_http_errors_from_plain_exceptions_still_have_a_code() -> None:
    """A non-Tico exception must not produce a payload the UI cannot read."""
    from tico_llm.core.server import _http_error

    http = _http_error(503, RuntimeError("socket closed"))

    assert http.detail["code"] == "tico_error"
    assert "socket closed" in http.detail["message"]


def test_http_error_never_sends_an_empty_message() -> None:
    """Some network exceptions render as an empty str(); describe() covers them."""
    from tico_llm.core.server import _http_error

    http = _http_error(503, ConnectionResetError())

    assert http.detail["message"].strip() != ""
    assert "ConnectionResetError" in http.detail["message"]


def test_the_version_tagline_follows_the_chosen_language() -> None:
    """It was hardcoded in Portuguese, so an English run came out mixed."""
    import importlib
    import os

    import tico_llm.cli.i18n as i18n
    import tico_llm.core.locale as locale_module

    seen = {}
    previous = os.environ.get("TICO_LANG")
    try:
        for lang in ("pt-BR", "en"):
            os.environ["TICO_LANG"] = lang
            importlib.reload(locale_module)
            importlib.reload(i18n)
            seen[lang] = i18n.t("version.tagline")
    finally:
        if previous is None:
            os.environ.pop("TICO_LANG", None)
        else:
            os.environ["TICO_LANG"] = previous
        importlib.reload(locale_module)
        importlib.reload(i18n)

    assert seen["pt-BR"] != seen["en"]
    assert "nuvem" in seen["pt-BR"]
    assert "cloud" in seen["en"]


def test_both_languages_define_the_same_keys() -> None:
    """A key present in one table and missing in the other reads as a crash.

    `t()` falls back to English, so a gap shows up as an English sentence in a
    Portuguese screen - the failure this whole file exists to prevent.
    """
    from tico_llm.cli.i18n import EN, PT_BR

    assert set(EN) == set(PT_BR)


def test_portuguese_sentences_are_actually_translated() -> None:
    """Catch a pt-BR value that is just the English string copied over.

    Technical nouns are the same in both languages and are listed here on
    purpose; everything else must differ, or it was never translated.
    """
    from tico_llm.cli.i18n import EN, PT_BR

    shared_terms = {
        "doctor.avx",
        "doctor.context_value",
        "doctor.memory_value",
        "doctor.row_cloud_free",
        "catalog.swap",
        "catalog.offload_layers_short",
        "catalog.col_ctx",
        "catalog.col_offload",
        "setup.step_title",
        "serve.panel_title",
        "service.logs_at",
        "service.next_autostart",
        "tui.cmd.mode_cloud",
        "chat.mode_usage_arg",
        # "local" is the same word in both languages.
        "chat.header_model",
    }

    untranslated = {
        key
        for key, value in EN.items()
        if key not in shared_terms and PT_BR.get(key) == value and len(value) > 3
    }
    assert not untranslated, f"sem traducao em pt-BR: {sorted(untranslated)}"


def test_a_real_terminal_is_not_declared_a_non_terminal(monkeypatch) -> None:
    """`force_terminal` is a tri-state, and False is not "unset".

    Rich reads True as "force a terminal", None as "auto-detect" and False as
    "force *not* a terminal". Passing the boolean directly told Rich there was
    no terminal on every run without `--color always`: no ANSI was emitted,
    and Live never animated, so a progress bar printed only its final line -
    after the download it was meant to show had already finished.
    """
    import sys

    class FakeTty:
        encoding = "utf-8"

        def isatty(self) -> bool:
            return True

        def write(self, _: str) -> int:
            return 0

        def flush(self) -> None:
            return None

    fake = FakeTty()
    monkeypatch.setattr(sys, "stdout", fake)
    monkeypatch.setattr(sys, "stderr", fake)

    ctx = CLIContext(color="auto")
    assert ctx.stdout_tty is True
    assert ctx.out.is_terminal is True, "um terminal real nao pode ser declarado nao-terminal"

    forced = CLIContext(color="always")
    assert forced.out.is_terminal is True

    off = CLIContext(color="never")
    assert off.out.no_color is True


def test_piped_output_stays_free_of_escape_codes() -> None:
    """Auto-detection must not start painting ANSI into a redirected stream."""
    ctx = CLIContext(color="auto")
    # pytest captures stdout, so this context is not a terminal.
    assert ctx.stdout_tty is False
    assert ctx.out.is_terminal is False

    as_json = CLIContext(json_output=True)
    assert as_json.out.is_terminal is False


def test_version_flag_answers_without_booting_anything() -> None:
    """`tico --version` is the form every other CLI accepts; it must not chat."""
    with patch("tico_llm.cli.main.run_chat_command") as run:
        for flag in ("--version", "-V"):
            result = CliRunner().invoke(app, [flag])
            assert result.exit_code == 0, flag
            assert __version__ in result.stdout, flag

    run.assert_not_called()


def test_version_flag_is_discoverable_in_help() -> None:
    """The error that sent users here suggested --verbose; help must offer both.

    The registered options are inspected rather than the rendered help: Rich
    wraps the option column to the terminal width, and on CI's 80 columns the
    flag is broken across lines. Asserting on the painted text would have been
    a test of the window size.
    """
    command = typer.main.get_command(app)
    flags = {opt for param in command.params for opt in param.opts}
    assert "--version" in flags
    assert "-V" in flags
    assert "--verbose" in flags

    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0


def _progress_on_a_terminal(monkeypatch: Any) -> HonestDownloadProgress:
    """A progress object with a real bar.

    `HonestDownloadProgress` only builds one when stdout is a terminal, and
    under pytest it never is - so the bar's own behaviour is untestable
    without standing in a stream that answers isatty() truthfully.
    """

    class FakeTty:
        encoding = "utf-8"

        def isatty(self) -> bool:
            return True

        def write(self, _: str) -> int:
            return 0

        def flush(self) -> None:
            return None

    fake = FakeTty()
    monkeypatch.setattr(sys, "stdout", fake)
    monkeypatch.setattr(sys, "stderr", fake)
    return HonestDownloadProgress(CLIContext(color="always"))


def test_a_cached_file_does_not_report_a_fabricated_transfer(monkeypatch: Any) -> None:
    """Nothing downloaded means no bar: `100% 1/1 bytes` was an invented number."""
    with _progress_on_a_terminal(monkeypatch) as prog:
        assert prog._progress is not None
        task_id, _cb = prog.run_task("llama-server")
        prog.mark_done(task_id, "llama-server ready (llama-server.exe)")
        assert [task.id for task in prog._progress.tasks] == []


def test_a_real_download_still_closes_its_bar_at_its_own_size(monkeypatch: Any) -> None:
    """With a real denominator the bar completes - and keeps that denominator."""
    with _progress_on_a_terminal(monkeypatch) as prog:
        assert prog._progress is not None
        task_id, cb = prog.run_task("model")
        cb(2_000_000_000, 4_000_000_000)
        prog.mark_done(task_id, "Model ready")
        task = prog._progress.tasks[task_id]
        assert task.total == 4_000_000_000
        assert task.completed == 4_000_000_000


def test_windows_autostart_uses_the_user_hive_not_the_scheduler() -> None:
    """Registering a scheduled task can be refused outright; HKCU cannot.

    Found by installing as an ordinary user: no task could be created at all,
    not even a six-line one opening Notepad, in the root folder or in one of
    its own - while the folder's ACL granted write to Authenticated Users.
    Something above that ACL says no, and `tico setup` ends with the autostart
    prompt, so it failed on the default path.
    """
    plan = build_plan(TicoSettings(), platform="windows")
    assert plan.register[0][:2] == ["reg", "add"]
    assert RUN_KEY in plan.register[0]
    assert RUN_VALUE in plan.register[0]
    assert plan.writes_definition is False
    assert not any(argv[0] == "schtasks" for argv in plan.register)


def test_uninstall_also_clears_a_task_left_by_an_older_version() -> None:
    """Upgrading must not leave two autostart entries racing each other."""
    plan = build_plan(TicoSettings(), platform="windows")
    assert any(argv[0] == "schtasks" and "/Delete" in argv for argv in plan.unregister)


def test_windows_status_points_at_the_registry_not_a_missing_file() -> None:
    """No file is written now; naming one would misdirect anyone debugging."""
    plan = build_plan(TicoSettings(), platform="windows")
    assert plan.location == RUN_KEY + "\\" + RUN_VALUE
    assert "autostart-task.xml" not in plan.location


def test_the_autostart_command_runs_the_windowless_executable() -> None:
    """A console executable in the Run key flashes a window at every sign-in."""
    plan = build_plan(
        TicoSettings(),
        platform="windows",
        gui_executable="C:\\Tico\\tico-daemon.exe",
    )
    assert "tico-daemon.exe" in plan.content
    assert "serve" in plan.content
