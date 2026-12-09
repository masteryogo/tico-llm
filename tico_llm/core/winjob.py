"""Tie child processes to this one's lifetime on Windows.

The problem
-----------
``llama-server`` holds gigabytes of weights resident. On POSIX a dying parent
leaves it reparented but reachable, and the recorded-PID sweep in
``local_runtime`` cleans it up. On Windows there is no such relationship at
all: kill the daemon uncleanly - a crash, Task Manager, a hard shutdown - and
``llama-server`` simply survives, holding that RAM until someone notices.

The sweep still catches it, but only on the *next* start. In between, the
memory stays pinned - on the 4 GB machines Tico exists for, that is the exact
failure the project is meant to prevent.

The fix
-------
A Windows Job Object with ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``. Every child
assigned to the job dies when the job's last handle closes, and the handle is
owned by this process, so the kernel enforces the cleanup whether we exit
gracefully, crash, or are killed outright. No code of ours has to run.

Everything here is ``ctypes`` against ``kernel32``, so it adds no dependency.
On any non-Windows platform the whole module degrades to no-ops.

This supplements the PID sweep rather than replacing it: the sweep still covers
processes orphaned by a Tico that predates this module, and the pre-existing
``llama-server`` of a user upgrading in place.
"""

from __future__ import annotations

import logging
import os
from typing import Final

logger = logging.getLogger(__name__)

IS_WINDOWS: Final = os.name == "nt"

#: Children die when the last handle to the job closes.
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: Final = 0x00002000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: Final = 9
_PROCESS_SET_QUOTA: Final = 0x0100
_PROCESS_TERMINATE: Final = 0x0001

_job_handle: int | None = None
_unavailable = False


def _create_job() -> int | None:
    """Create the process-wide job, or return None if Windows refuses."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
        )]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.POINTER(ctypes.c_ulong)),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    # An unnamed job: nothing else can open it, and it is released with us.
    handle = kernel32.CreateJobObjectW(None, None)
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")

    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel32.SetInformationJobObject(
        handle,
        _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
        ctypes.byref(info),
        ctypes.sizeof(info),
    ):
        err = ctypes.get_last_error()
        kernel32.CloseHandle(handle)
        raise OSError(err, "SetInformationJobObject failed")

    return handle


def assign(pid: int) -> bool:
    """Put ``pid`` under this process's job. Returns whether it took effect.

    Never raises: a failure here must not stop the daemon from serving. The
    caller keeps the recorded-PID sweep as its fallback, so the worst case is
    the behaviour Tico already had.
    """
    global _job_handle, _unavailable

    if not IS_WINDOWS or _unavailable:
        return False

    import ctypes

    # Creating the job is what can be structurally impossible: nested jobs are
    # refused before Windows 8, and some sandboxes and CI runners already place
    # us in a job that disallows breakaway. That failure is permanent, so it
    # disables the module. A failure on one child is not: the process may have
    # died between spawn and assign, and the next child deserves the job.
    try:
        if _job_handle is None:
            _job_handle = _create_job()
    except OSError as exc:
        _unavailable = True
        logger.warning(
            "Windows Job Object unavailable (%s); falling back to the "
            "recorded-PID sweep for orphaned llama-server processes.",
            exc,
        )
        return False

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        child = kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
        if not child:
            raise OSError(ctypes.get_last_error(), f"OpenProcess({pid}) failed")
        try:
            if not kernel32.AssignProcessToJobObject(_job_handle, child):
                raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")
        finally:
            kernel32.CloseHandle(child)
        return True
    except OSError as exc:
        logger.warning("Could not put pid %s under the job object: %s", pid, exc)
        return False
