"""Guards for the Windows Job Object that ties llama-server to the daemon.

The module exists so that a daemon killed uncleanly does not leave
``llama-server`` holding gigabytes of RAM until the next start. These tests
cover the two properties that matter everywhere: it must never raise into the
spawn path, and it must never do anything at all off Windows.
"""

from __future__ import annotations

import os

import pytest

from tico_llm.core import winjob


def test_assign_never_raises_on_a_bogus_pid() -> None:
    """A failure here must not take the daemon down with it.

    ``assign`` is called immediately after spawning, inside the start path. If
    it raised, a Windows-specific quirk would become a failure to serve at all
    - strictly worse than the orphan it is meant to prevent.
    """
    assert winjob.assign(0x7FFFFFFF) is False


def test_one_failed_child_does_not_disable_the_job(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only an unusable job is permanent; a dead child is not.

    An earlier version set the module-wide ``_unavailable`` flag on any error,
    so a single process that died between spawn and assign silently turned the
    protection off for every later llama-server in that daemon's lifetime.
    """
    monkeypatch.setattr(winjob, "_unavailable", False)
    winjob.assign(0x7FFFFFFF)
    assert winjob._unavailable is False


@pytest.mark.skipif(os.name != "nt", reason="Job Objects are a Windows facility")
def test_a_real_process_is_accepted() -> None:
    """The ctypes plumbing must actually work, not merely fail quietly.

    Without this, every other test here would still pass if ``assign`` were a
    stub that always returned False.
    """
    monkeypatched = winjob._unavailable
    winjob._unavailable = False
    try:
        assert winjob.assign(os.getpid()) is True
    finally:
        winjob._unavailable = monkeypatched


@pytest.mark.skipif(os.name == "nt", reason="checks the non-Windows no-op path")
def test_off_windows_it_is_a_no_op() -> None:
    """Linux and macOS rely on the recorded-PID sweep; this must stay inert."""
    assert winjob.IS_WINDOWS is False
    assert winjob.assign(os.getpid()) is False
