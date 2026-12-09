"""Per-user autostart definitions for the Tico daemon.

Tico runs as a *user* agent, never as a system service: the daemon reads
``~/.tico`` for configuration, API keys and the auth token, and on Windows it
needs a real desktop session to reach the GPU. A root/SYSTEM service would have
neither.

Everything in this module is pure: it computes file contents and the argv of
the commands that register them, but never touches the filesystem or spawns a
process. That keeps the three platform formats testable on any machine, and
leaves every side effect to the caller.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape as xml_escape

from tico_llm.core.config import TicoSettings

Platform = Literal["linux", "darwin", "windows"]

#: launchd label and Windows task name. Matches the Tauri bundle identifier.
SERVICE_LABEL = "dev.tico.daemon"
#: systemd unit file name, used with ``systemctl --user``.
UNIT_NAME = "tico.service"
#: Display name of the Windows scheduled task. Kept so an entry registered by
#: an older version can still be found and removed.
TASK_NAME = "Tico Daemon"
#: Registry path and value name of the Windows autostart entry.
RUN_KEY = "HKCU" + chr(92) + chr(92).join(
    ["Software", "Microsoft", "Windows", "CurrentVersion", "Run"]
)
RUN_VALUE = "Tico"


class UnsupportedPlatformError(RuntimeError):
    """Raised when autostart is requested on a platform we have no format for."""


def current_platform() -> Platform:
    """Map ``sys.platform`` onto the three families we generate definitions for."""
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "darwin"
    if sys.platform in {"win32", "cygwin"}:
        return "windows"
    raise UnsupportedPlatformError(
        f"Tico has no autostart definition for {sys.platform!r}. "
        "Start the daemon manually with `tico serve`."
    )


def daemon_command(settings: TicoSettings, *, executable: str | None = None) -> list[str]:
    """Build the argv a service manager should run.

    Prefers an absolute path to the ``tico`` console script, because a service
    manager starts with a minimal environment and must not depend on ``PATH``.
    Falls back to ``<python> -m tico_llm.cli.main``, which is always correct
    inside the interpreter that imported this module.
    """
    if executable:
        # Trusted verbatim: the caller may be generating a definition for a
        # platform other than this one, where host path semantics do not apply.
        launcher = [executable]
    elif found := shutil.which("tico"):
        launcher = [str(Path(found).resolve())]
    else:
        launcher = [sys.executable, "-m", "tico_llm.cli.main"]
    return [*launcher, "serve", "--host", settings.host, "--port", str(settings.port)]


def windowless_executable(executable: str | None = None) -> str | None:
    """Absolute path to ``tico-daemon``, the entry built without a console.

    Returns None when it cannot be found, which makes the caller fall back to
    ``tico`` - correct but noisy, since a console executable started from the
    Run key flashes a window at every sign-in. It is missing only when the
    package was installed before this entry point existed.
    """
    if executable:
        return executable
    found = shutil.which("tico-daemon")
    return str(Path(found).resolve()) if found else None


def _quote_systemd(argv: list[str]) -> str:
    """Join argv for ``ExecStart=``, quoting the parts that need it."""
    parts = []
    for arg in argv:
        if any(ch.isspace() or ch in '"\\' for ch in arg):
            escaped = arg.replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'"{escaped}"')
        else:
            parts.append(arg)
    return " ".join(parts)


def systemd_unit(argv: list[str], settings: TicoSettings) -> str:
    """A ``systemctl --user`` unit.

    ``KillMode=control-group`` (the default, stated here for the record) is what
    makes this the best-behaved of the three: systemd tears down the whole
    cgroup, so a ``llama-server`` child cannot outlive the daemon.
    """
    return f"""[Unit]
Description=Tico local LLM daemon
Documentation=https://github.com/masteryogo/tico-llm
After=network-online.target

[Service]
Type=simple
ExecStart={_quote_systemd(argv)}
Environment=TICO_DATA_DIR={settings.data_dir}
Restart=on-failure
RestartSec=5
KillMode=control-group
TimeoutStopSec=30

[Install]
WantedBy=default.target
"""


def launchd_plist(argv: list[str], settings: TicoSettings) -> str:
    """A ``~/Library/LaunchAgents`` property list.

    ``AbandonProcessGroup`` is left out, so it defaults to false and launchd
    signals the whole process group, reaping ``llama-server`` with the daemon.
    """
    args = "\n".join(f"        <string>{xml_escape(arg)}</string>" for arg in argv)
    log_dir = settings.data_dir / "logs"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" \
"http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{SERVICE_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
{args}
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>TICO_DATA_DIR</key>
        <string>{xml_escape(str(settings.data_dir))}</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>
    <key>StandardOutPath</key>
    <string>{xml_escape(str(log_dir / "daemon.log"))}</string>
    <key>StandardErrorPath</key>
    <string>{xml_escape(str(log_dir / "daemon.err.log"))}</string>
</dict>
</plist>
"""


@dataclass(frozen=True)
class ServicePlan:
    """Everything needed to install, remove or inspect the autostart entry.

    ``definition_path`` is where ``content`` must be written. The command lists
    are argv, never shell strings, so the caller can run them without a shell.
    """

    platform: Platform
    definition_path: Path
    content: str
    argv: list[str]
    register: list[list[str]] = field(default_factory=list)
    unregister: list[list[str]] = field(default_factory=list)
    status: list[str] = field(default_factory=list)
    #: Directories that must exist before the manager starts the daemon.
    extra_dirs: list[Path] = field(default_factory=list)
    #: True when removing the entry should also delete ``definition_path``.
    removes_definition_file: bool = True
    #: False when the entry lives entirely in the manager's own store, so there
    #: is no file to write - the Windows registry key, for instance.
    writes_definition: bool = True
    #: Human-readable note surfaced by the CLI after a successful install.
    note: str | None = None

    @property
    def location(self) -> str:
        """Where the registered entry actually lives, for the CLI to report.

        On Windows that is a registry value, not a file: showing the path of a
        definition that is never written would send anyone debugging their
        autostart to an absent file.
        """
        if self.platform == "windows":
            return RUN_KEY + "\\" + RUN_VALUE
        return str(self.definition_path)


def _home(override: Path | None = None) -> Path:
    return override if override is not None else Path(os.path.expanduser("~"))


def build_plan(
    settings: TicoSettings,
    *,
    platform: Platform | None = None,
    executable: str | None = None,
    gui_executable: str | None = None,
    linger: bool = False,
    home: Path | None = None,
) -> ServicePlan:
    """Compute the autostart plan for ``platform`` (defaults to this machine).

    ``linger`` only applies to Linux: it adds ``loginctl enable-linger``, which
    is what turns a user unit into something that really starts at boot, before
    anyone signs in. Without it the unit starts at login, which is what most
    desktop users actually want. ``home`` overrides the user directory, which
    lets callers (and tests) generate a definition for another machine.
    """
    target = platform or current_platform()
    argv = daemon_command(settings, executable=executable)
    base = _home(home)
    if target == "windows":
        gui_executable = windowless_executable(gui_executable) or executable

    if target == "linux":
        path = base / ".config" / "systemd" / "user" / UNIT_NAME
        register = [
            ["systemctl", "--user", "daemon-reload"],
            ["systemctl", "--user", "enable", "--now", UNIT_NAME],
        ]
        if linger:
            register.insert(0, ["loginctl", "enable-linger"])
        return ServicePlan(
            platform=target,
            definition_path=path,
            content=systemd_unit(argv, settings),
            argv=argv,
            register=register,
            unregister=[
                ["systemctl", "--user", "disable", "--now", UNIT_NAME],
                ["systemctl", "--user", "daemon-reload"],
            ],
            status=["systemctl", "--user", "is-active", UNIT_NAME],
            note="journalctl --user -u tico -f" if not linger else None,
        )

    if target == "darwin":
        path = base / "Library" / "LaunchAgents" / f"{SERVICE_LABEL}.plist"
        return ServicePlan(
            platform=target,
            definition_path=path,
            content=launchd_plist(argv, settings),
            argv=argv,
            register=[["launchctl", "load", "-w", str(path)]],
            unregister=[["launchctl", "unload", "-w", str(path)]],
            status=["launchctl", "list", SERVICE_LABEL],
            extra_dirs=[settings.data_dir / "logs"],
            note=str(settings.data_dir / "logs" / "daemon.log"),
        )

    # Windows: a value under the user's own Run key, not a scheduled task.
    #
    # The Task Scheduler was the obvious choice and was wrong. Registering a
    # task can be refused outright - on the machine where this was found, no
    # task could be created at all, not even a six-line one opening Notepad,
    # neither in the root folder nor in a subfolder of its own, while the
    # folder's ACL plainly granted write to Authenticated Users. Group policy,
    # MDM or security software sits above that ACL, and `tico setup` ends with
    # the autostart prompt, so the failure met users on the default path.
    #
    # The Run key cannot be refused that way: it is HKCU, the user's own hive.
    # It is also what Docker Desktop, Steam and Chrome use. The price is no
    # restart-on-failure, which the scheduler offered - and partly took back,
    # since it ends tasks with TerminateProcess, leaving llama-server orphaned
    # with gigabytes of weights resident.
    command = subprocess.list2cmdline(daemon_command(settings, executable=gui_executable))
    return ServicePlan(
        platform="windows",
        definition_path=settings.data_dir / "autostart-task.xml",
        content=command,
        argv=argv,
        register=[["reg", "add", RUN_KEY, "/v", RUN_VALUE, "/t", "REG_SZ", "/d", command, "/f"]],
        unregister=[
            ["reg", "delete", RUN_KEY, "/v", RUN_VALUE, "/f"],
            ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
        ],
        status=["reg", "query", RUN_KEY, "/v", RUN_VALUE],
        # The old scheduled task is deleted alongside its XML, so upgrading
        # from 0.3.0 or earlier does not leave two autostart entries behind.
        removes_definition_file=True,
        writes_definition=False,
        note=str(settings.data_dir / "logs" / "daemon.log"),
    )


# ---------------------------------------------------------------------------
# Side effects. Everything above is pure; everything below touches the system.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CommandResult:
    """Outcome of one registration command."""

    argv: list[str]
    returncode: int
    output: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def _run(argv: list[str]) -> CommandResult:
    """Run ``argv`` without a shell, capturing both streams together."""
    try:
        proc = subprocess.run(  # noqa: S603 - argv is built here, never user input
            argv,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except FileNotFoundError:
        return CommandResult(argv, 127, f"{argv[0]}: command not found")
    except subprocess.TimeoutExpired:
        return CommandResult(argv, 124, f"{argv[0]}: timed out")
    return CommandResult(argv, proc.returncode, (proc.stdout + proc.stderr).strip())


def write_definition(plan: ServicePlan) -> Path:
    """Write the service definition, creating the directories it needs.

    The Windows task XML declares ``encoding="UTF-16"``; ``schtasks /XML``
    rejects the file if the bytes do not match that declaration.
    """
    plan.definition_path.parent.mkdir(parents=True, exist_ok=True)
    for extra in plan.extra_dirs:
        # launchd refuses to start an agent whose log directory is missing.
        extra.mkdir(parents=True, exist_ok=True)
    encoding = "utf-16" if plan.platform == "windows" else "utf-8"
    plan.definition_path.write_text(plan.content, encoding=encoding)
    return plan.definition_path


def install(plan: ServicePlan) -> list[CommandResult]:
    """Write the definition and register it with the platform's service manager."""
    if plan.writes_definition:
        write_definition(plan)
    results: list[CommandResult] = []
    for argv in plan.register:
        result = _run(argv)
        results.append(result)
        if not result.ok:
            break
    return results


def uninstall(plan: ServicePlan) -> list[CommandResult]:
    """Deregister the entry and remove its definition file.

    Deliberately idempotent: a failing deregistration is reported but does not
    stop the file from being removed, so a half-installed state can be cleared.
    """
    results = [_run(argv) for argv in plan.unregister]
    if plan.removes_definition_file:
        plan.definition_path.unlink(missing_ok=True)
    return results


def query_status(plan: ServicePlan) -> CommandResult:
    """Ask the service manager whether the entry is registered."""
    return _run(plan.status)
