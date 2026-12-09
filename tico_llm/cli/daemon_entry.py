"""Windowless entry point for the autostarted daemon.

``tico.exe`` is a console executable, so starting it from the registry's ``Run``
key would open a black console window at every sign-in. Declaring this module
under ``[project.gui-scripts]`` makes the installer build ``tico-daemon.exe``
in the Windows GUI subsystem instead, which has no console at all.

That is also the catch: a GUI-subsystem process is handed no standard streams,
so ``sys.stdout`` and ``sys.stderr`` are ``None`` and the first log line would
raise. Redirecting them to a file is not a nicety here - it is what keeps the
daemon alive, and it is why this entry point exists as a module rather than as
a second name pointing at ``main:app``.

Nothing about this file is Windows-only in principle, but no other platform
needs it: systemd and launchd both capture the streams themselves.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TextIO


def _log_path() -> Path:
    """Where a daemon with no console writes what it would have printed."""
    log_dir = Path.home() / ".tico" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "daemon.log"


def redirect_streams(target: Path | None = None) -> TextIO:
    """Give the process the streams the GUI subsystem did not hand it.

    Three choices worth stating. The file is opened line-buffered, because a
    daemon that hangs would otherwise lose the last few kilobytes - precisely
    the lines that explain the hang. It is appended to, not truncated: the
    record of the previous crash matters most at the moment a restart would
    erase it. And this runs before the CLI is imported, since uvicorn builds
    its logging at import time and would bind a handler to a ``None`` stream,
    failing much later and far from the cause.
    """
    # SIM115 wants a context manager, which is exactly wrong here: the handle
    # must outlive this call - it becomes the process's stdout, and a `with`
    # would close it on the next line. The OS closes it when the daemon exits.
    handle = open(  # noqa: SIM115
        target or _log_path(), "a", encoding="utf-8", buffering=1
    )
    sys.stdout = handle
    sys.stderr = handle
    return handle


def main() -> None:
    """Run the Tico CLI with no console attached."""
    redirect_streams()

    from tico_llm.cli.main import app

    # Default to `serve` so the Run-key value can be the bare executable, while
    # explicit arguments still win - the installed entry is written with them.
    if len(sys.argv) == 1:
        sys.argv.append("serve")

    app()


if __name__ == "__main__":
    main()
