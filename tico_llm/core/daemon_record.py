"""On-disk record of the running daemon, so a newcomer can take its port.

A daemon that holds port 8000 but speaks an older API is worse than no daemon
at all: clients attach to it, send config it silently drops, and ask for
endpoints it does not have. Taking the port away from it requires knowing
*which process* to stop, and ``netstat`` cannot say whether the listener is
ours. This module is that missing link -- the daemon writes down who it is,
and a newcomer reads the note.

The graceful path is ``POST /api/shutdown``; this record is the fallback for
the daemon that is alive enough to hold the port but too wedged to answer.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from tico_llm.core.config import TicoSettings

logger = logging.getLogger(__name__)

#: Filename under the data directory describing the live daemon.
RECORD_NAME = "daemon.json"

#: Seconds of drift tolerated when matching a process's creation time. The
#: value is read back from the OS, not from a clock we control, so exact
#: equality is unsafe across a float round-trip through JSON.
_CREATE_TIME_EPSILON = 1.0


def record_path(settings: TicoSettings) -> Path:
    """Where the live daemon's record is kept."""
    return settings.data_dir / RECORD_NAME


def write_record(settings: TicoSettings, port: int, api_version: int) -> None:
    """Note down this process as the daemon holding ``port``.

    ``create_time`` is what makes the record trustworthy. Operating systems
    recycle PIDs, so a successor process can inherit the number of a daemon
    that died; killing on the PID alone would eventually kill a stranger. The
    pair (pid, create_time) is unique for the life of the machine.
    """
    proc = psutil.Process()
    payload = {
        "pid": os.getpid(),
        "create_time": proc.create_time(),
        "exe": sys.executable,
        "port": port,
        "api_version": api_version,
        "started_at": time.time(),
    }
    with contextlib.suppress(OSError):
        settings.ensure_dirs()
        record_path(settings).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def clear_record(settings: TicoSettings) -> None:
    """Remove the record on a clean shutdown."""
    with contextlib.suppress(OSError):
        record_path(settings).unlink(missing_ok=True)


def read_record(settings: TicoSettings) -> dict[str, Any] | None:
    """Read the record, or ``None`` when it is missing or unreadable.

    A corrupt record is treated as absent rather than fatal: it only ever
    costs us the fallback path, and refusing to start because of a damaged
    note would be a worse failure than the one it guards against.
    """
    try:
        data = json.loads(record_path(settings).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _recorded_process(record: dict[str, Any]) -> psutil.Process | None:
    """The live process the record describes, if it is still that process."""
    pid = record.get("pid")
    if not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
        return None
    try:
        proc = psutil.Process(pid)
        actual = proc.create_time()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None
    recorded = record.get("create_time")
    # No creation time means a record from a build that did not write one. We
    # cannot prove the PID still belongs to the daemon, and an unprovable kill
    # is not worth making: let the caller report instead.
    if not isinstance(recorded, (int, float)):
        return None
    if abs(actual - float(recorded)) > _CREATE_TIME_EPSILON:
        return None
    return proc


def terminate_recorded(settings: TicoSettings, timeout: float = 10.0) -> int | None:
    """Stop the daemon named in the record. Returns the PID actually stopped.

    Asks politely first and only escalates to a kill once the deadline passes,
    so the daemon gets the chance to run its own shutdown path and release the
    llama-server it spawned.
    """
    record = read_record(settings)
    if record is None:
        return None
    proc = _recorded_process(record)
    if proc is None:
        # The record outlived its process: clear it so the next start does not
        # keep consulting a note about a daemon that is long gone.
        clear_record(settings)
        return None
    pid = proc.pid
    try:
        proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except psutil.TimeoutExpired:
            logger.warning("Daemon %s ignored terminate; killing it.", pid)
            proc.kill()
            proc.wait(timeout=timeout)
    except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
        logger.warning("Could not stop daemon %s (%s).", pid, exc)
        return None
    clear_record(settings)
    return pid
