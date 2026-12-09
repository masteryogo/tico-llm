"""Autostart definitions and stale-process recovery.

The generators are pure, so every platform is exercised from any host. Nothing
here registers a real service or kills a real process.
"""

from __future__ import annotations

import plistlib
from configparser import ConfigParser
from pathlib import Path

import pytest

from tico_llm.core.config import TicoSettings
from tico_llm.core.local_runtime import (
    PIDFILE_NAMES,
    pidfile_path,
    reap_stale_servers,
)
from tico_llm.core.service import (
    RUN_KEY,
    SERVICE_LABEL,
    TASK_NAME,
    UNIT_NAME,
    build_plan,
    daemon_command,
    write_definition,
)

PLATFORMS = ["linux", "darwin", "windows"]


@pytest.fixture
def settings(tmp_path: Path) -> TicoSettings:
    return TicoSettings(data_dir=tmp_path)


# ---------------------------------------------------------------------------
# Command construction
# ---------------------------------------------------------------------------


def test_daemon_command_carries_the_configured_bind(settings: TicoSettings) -> None:
    settings.host = "127.0.0.1"
    settings.port = 9999
    argv = daemon_command(settings, executable="/usr/local/bin/tico")
    assert argv == [
        "/usr/local/bin/tico",
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        "9999",
    ]


def test_an_explicit_executable_is_not_rewritten(settings: TicoSettings) -> None:
    """A POSIX path must survive generation on a Windows host, and vice versa."""
    argv = daemon_command(settings, executable="/opt/homebrew/bin/tico")
    assert argv[0] == "/opt/homebrew/bin/tico"


def test_falls_back_to_the_module_when_no_console_script_exists(
    settings: TicoSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tico_llm.core.service.shutil.which", lambda _: None)
    argv = daemon_command(settings)
    assert argv[1:3] == ["-m", "tico_llm.cli.main"]


# ---------------------------------------------------------------------------
# Generated definitions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("platform", PLATFORMS)
def test_every_platform_produces_a_usable_plan(
    settings: TicoSettings, tmp_path: Path, platform: str
) -> None:
    plan = build_plan(
        settings, platform=platform, executable="/usr/local/bin/tico", home=tmp_path
    )
    assert plan.platform == platform
    assert plan.content.strip()
    assert plan.register and plan.unregister and plan.status
    # argv, never shell strings: no element may be a joined command line.
    for argv in [*plan.register, *plan.unregister, plan.status]:
        assert all(isinstance(part, str) for part in argv)


def test_systemd_unit_parses_and_kills_the_whole_cgroup(
    settings: TicoSettings, tmp_path: Path
) -> None:
    plan = build_plan(
        settings, platform="linux", executable="/usr/local/bin/tico", home=tmp_path
    )
    assert plan.definition_path == tmp_path / ".config/systemd/user" / UNIT_NAME

    parser = ConfigParser()
    parser.optionxform = str  # systemd keys are case-sensitive
    parser.read_string(plan.content)
    assert parser["Service"]["ExecStart"].startswith("/usr/local/bin/tico serve")
    # The reason a stray llama-server cannot outlive the daemon on Linux.
    assert parser["Service"]["KillMode"] == "control-group"
    assert parser["Install"]["WantedBy"] == "default.target"


def test_linger_is_opt_in(settings: TicoSettings, tmp_path: Path) -> None:
    without = build_plan(settings, platform="linux", home=tmp_path)
    with_linger = build_plan(settings, platform="linux", home=tmp_path, linger=True)
    assert ["loginctl", "enable-linger"] not in without.register
    assert with_linger.register[0] == ["loginctl", "enable-linger"]


def test_launchd_plist_is_valid_and_runs_at_load(
    settings: TicoSettings, tmp_path: Path
) -> None:
    plan = build_plan(
        settings, platform="darwin", executable="/opt/homebrew/bin/tico", home=tmp_path
    )
    parsed = plistlib.loads(plan.content.encode("utf-8"))
    assert parsed["Label"] == SERVICE_LABEL
    assert parsed["RunAtLoad"] is True
    assert parsed["ProgramArguments"][0] == "/opt/homebrew/bin/tico"
    # Omitting AbandonProcessGroup is what makes launchd reap llama-server.
    assert "AbandonProcessGroup" not in parsed


def test_windows_plan_registers_a_run_key_value(
    settings: TicoSettings, tmp_path: Path
) -> None:
    """The scheduler is gone: a task can be refused, the user's own hive cannot."""
    plan = build_plan(
        settings,
        platform="windows",
        gui_executable=r"C:\Tico\tico-daemon.exe",
        home=tmp_path,
    )
    assert plan.register[0][:2] == ["reg", "add"]
    assert RUN_KEY in plan.register[0]
    assert r"C:\Tico\tico-daemon.exe" in plan.content
    # The old task is still deleted on uninstall, so an upgrade from 0.3.0 or
    # earlier does not leave two entries starting the daemon twice.
    assert any(TASK_NAME in argv for argv in plan.unregister)


def test_a_path_with_spaces_survives_each_format(tmp_path: Path) -> None:
    """Windows installs land in `Program Files`; unquoted paths break there."""
    settings = TicoSettings(data_dir=tmp_path)
    exe = "/opt/my apps/tico"
    unit = build_plan(
        settings, platform="linux", executable=exe, home=tmp_path
    ).content
    assert '"/opt/my apps/tico"' in unit

    plist = build_plan(settings, platform="darwin", executable=exe, home=tmp_path)
    assert plistlib.loads(plist.content.encode())["ProgramArguments"][0] == exe


def test_a_windows_path_with_spaces_is_quoted_for_the_run_key(
    tmp_path: Path,
) -> None:
    """The Run key holds one command line, so the exe path must quote itself."""
    settings = TicoSettings(data_dir=tmp_path)
    plan = build_plan(
        settings,
        platform="windows",
        gui_executable=r"C:\Program Files\Tico\tico-daemon.exe",
        home=tmp_path,
    )
    expected = chr(34) + r"C:\Program Files\Tico\tico-daemon.exe" + chr(34)
    assert plan.content.startswith(expected)


# ---------------------------------------------------------------------------
# Writing to disk
# ---------------------------------------------------------------------------


def test_write_definition_creates_parents(settings: TicoSettings, tmp_path: Path) -> None:
    plan = build_plan(settings, platform="linux", home=tmp_path / "fresh")
    path = write_definition(plan)
    assert path.exists()
    assert path.read_text(encoding="utf-8") == plan.content


def test_windows_writes_no_definition_file(
    settings: TicoSettings, tmp_path: Path
) -> None:
    """The entry lives in the registry; an empty XML beside it would be litter."""
    plan = build_plan(settings, platform="windows", home=tmp_path)
    assert plan.writes_definition is False


def test_launchd_log_directory_is_created(settings: TicoSettings, tmp_path: Path) -> None:
    plan = build_plan(settings, platform="darwin", home=tmp_path)
    write_definition(plan)
    assert (settings.data_dir / "logs").is_dir()


# ---------------------------------------------------------------------------
# Stale process recovery
# ---------------------------------------------------------------------------


def test_reaping_is_a_no_op_without_pidfiles(settings: TicoSettings) -> None:
    assert reap_stale_servers(settings) == []


def test_a_recycled_pid_is_never_killed(settings: TicoSettings) -> None:
    """The guard that keeps this from killing an unrelated program.

    The PID of the running test process is alive but is not a llama-server
    under our data directory, so it must survive and the file must be cleared.
    """
    import os

    pidfile_path(settings, "chat").write_text(str(os.getpid()), encoding="utf-8")
    assert reap_stale_servers(settings) == []
    assert not pidfile_path(settings, "chat").exists()


def test_a_dead_pid_only_clears_the_file(settings: TicoSettings) -> None:
    # 2**22 is above every platform's default pid_max, so it cannot be live.
    pidfile_path(settings, "chat").write_text(str(2**22), encoding="utf-8")
    assert reap_stale_servers(settings) == []
    assert not pidfile_path(settings, "chat").exists()


def test_a_corrupt_pidfile_is_ignored(settings: TicoSettings) -> None:
    pidfile_path(settings, "chat").write_text("not a number", encoding="utf-8")
    assert reap_stale_servers(settings) == []


def test_both_servers_have_distinct_pidfiles(settings: TicoSettings) -> None:
    paths = {pidfile_path(settings, kind) for kind in PIDFILE_NAMES}
    assert len(paths) == len(PIDFILE_NAMES)
