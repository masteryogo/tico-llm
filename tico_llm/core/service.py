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
#: Display name of the Windows scheduled task.
TASK_NAME = "Tico Daemon"


def current_user_id(env: dict[str, str] | None = None) -> str:
    r"""``DOMAIN\user`` for the Windows task's ``<UserId>``.

    Without a ``<UserId>`` the Task Scheduler treats the definition as a
    machine-wide task, and registering one in the root folder requires
    elevation - which is why ``schtasks /Create`` answered "Access denied"
    on every ordinary install. Naming the current account makes it a personal
    task, which an unprivileged user may register.
    """
    source = os.environ if env is None else env
    user = source.get("USERNAME", "")
    domain = source.get("USERDOMAIN", "")
    if domain and user:
        return domain + "\\" + user
    return user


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


def windows_task_xml(
    argv: list[str], settings: TicoSettings, user_id: str | None = None
) -> str:
    """A Task Scheduler definition, registered with ``schtasks /Create /XML``.

    The XML form is used instead of ``schtasks`` flags because the flags cannot
    express ``Hidden`` (no console window on every logon) or the restart policy.

    Caveat worth knowing: Task Scheduler ends a task with ``TerminateProcess``,
    which delivers no signal Python can catch on Windows. The daemon therefore
    does not run its shutdown path, and a running ``llama-server`` is left
    orphaned. Linux and macOS do not share this flaw.
    """
    program = xml_escape(argv[0])
    arguments = xml_escape(" ".join(argv[1:]))
    workdir = xml_escape(str(settings.data_dir))
    account = xml_escape(user_id if user_id is not None else current_user_id())
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Starts the Tico local LLM daemon when you sign in.</Description>
    <URI>\\{TASK_NAME}</URI>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{account}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{program}</Command>
      <Arguments>{arguments}</Arguments>
      <WorkingDirectory>{workdir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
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
    #: Human-readable note surfaced by the CLI after a successful install.
    note: str | None = None


def _home(override: Path | None = None) -> Path:
    return override if override is not None else Path(os.path.expanduser("~"))


def build_plan(
    settings: TicoSettings,
    *,
    platform: Platform | None = None,
    executable: str | None = None,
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

    # Windows: the task lives in the Task Scheduler store, so the XML on disk is
    # only an input to schtasks. Keeping it lets `tico service status` show what
    # was registered without parsing the scheduler's own export.
    path = settings.data_dir / "autostart-task.xml"
    return ServicePlan(
        platform="windows",
        definition_path=path,
        content=windows_task_xml(argv, settings),
        argv=argv,
        register=[["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(path), "/F"]],
        unregister=[["schtasks", "/Delete", "/TN", TASK_NAME, "/F"]],
        status=["schtasks", "/Query", "/TN", TASK_NAME],
        removes_definition_file=True,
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
