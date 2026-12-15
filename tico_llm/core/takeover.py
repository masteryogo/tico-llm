"""Deciding whether a daemon already on the port may be replaced.

The failure this prevents is silent, which is what makes it expensive: a
daemon from an older build answers on port 8000, a newer client attaches to
it, and every config field the old build does not know is accepted and
dropped. Nothing errors; a toggle simply never turns on.

A client cannot detect that by comparing release versions -- two builds that
disagree about whole endpoints can both call themselves ``0.4.0``. The signal
is :data:`tico_llm.core.server.API_VERSION`, and this module is what acts on
it: probe whoever holds the port, and replace them only when the contract
differs and the holder is provably ours.
"""

from __future__ import annotations

import contextlib
import socket
import time
from dataclasses import dataclass
from typing import Literal

import httpx
import psutil

from tico_llm.core.config import TicoSettings
from tico_llm.core.daemon_record import terminate_recorded

#: A daemon that predates ``api_version`` reports none. Absence is not unknown
#: -- it dates the build precisely, to before the field existed.
LEGACY_API_VERSION = 0

#: How long to wait for `/health`. Loopback, so slowness means trouble.
PROBE_TIMEOUT = 2.0

#: How long a daemon gets to release the port after being asked to stop.
RELEASE_TIMEOUT = 15.0


@dataclass(frozen=True)
class Probe:
    """What answered on the port, if anything."""

    #: ``free`` -- nothing listening; ``tico`` -- our daemon; ``foreign`` --
    #: something else answered, or the listener did not speak our HTTP at all.
    kind: Literal["free", "tico", "foreign"]
    api_version: int = LEGACY_API_VERSION
    pid: int | None = None
    version: str = ""

    @property
    def is_stale(self) -> bool:
        """Whether this daemon speaks a different contract than we do."""
        from tico_llm.core.server import API_VERSION

        return self.kind == "tico" and self.api_version != API_VERSION


def probe_port(host: str, port: int, timeout: float = PROBE_TIMEOUT) -> Probe:
    """Ask whoever holds ``port`` to identify itself."""
    if not _port_in_use(host, port):
        return Probe(kind="free")
    try:
        resp = httpx.get(f"http://{host}:{port}/health", timeout=timeout)
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        # Holding the port but not answering our health check: it may be a
        # wedged daemon of ours, but nothing proves that, and the cost of
        # guessing wrong is killing a stranger's process.
        return Probe(kind="foreign")
    if not isinstance(data, dict) or data.get("service") != "tico":
        return Probe(kind="foreign")
    raw = data.get("api_version", LEGACY_API_VERSION)
    pid = data.get("pid")
    if not isinstance(pid, int):
        # A daemon too old to report its own pid is exactly the one a user is
        # most likely to have to stop by hand, so the number has to come from
        # somewhere. The listening socket knows it.
        pid = pid_holding_port(port)
    return Probe(
        kind="tico",
        api_version=raw if isinstance(raw, int) else LEGACY_API_VERSION,
        pid=pid,
        version=str(data.get("version", "")),
    )


def pid_holding_port(port: int) -> int | None:
    """The PID listening on ``port``, when the OS will tell us.

    Reading another process's connections needs privileges this one may not
    have, so failure here is ordinary and simply means the caller reports
    less detail.
    """
    try:
        for conn in psutil.net_connections(kind="inet"):
            if (
                conn.laddr
                and conn.laddr.port == port
                and conn.status == psutil.CONN_LISTEN
                and conn.pid
            ):
                return conn.pid
    except (psutil.AccessDenied, psutil.Error, OSError):
        return None
    return None


def _port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(PROBE_TIMEOUT)
        return sock.connect_ex((host, port)) == 0


def _wait_for_release(host: str, port: int, deadline: float) -> bool:
    while time.monotonic() < deadline:
        if not _port_in_use(host, port):
            return True
        time.sleep(0.25)
    return not _port_in_use(host, port)


@dataclass(frozen=True)
class Takeover:
    """What happened when we tried to claim the port."""

    #: ``free`` -- nothing was there; ``taken`` -- we replaced a stale daemon;
    #: ``occupied_same`` -- a daemon on our own contract is running, left
    #: alone; ``occupied_foreign`` -- not ours, never touched; ``failed`` -- a
    #: stale daemon would not let go.
    outcome: Literal["free", "taken", "occupied_same", "occupied_foreign", "failed"]
    probe: Probe
    stopped_pid: int | None = None


@dataclass(frozen=True)
class StopResult:
    """What happened when asked to stop the daemon on ``port``."""

    outcome: Literal["not_running", "stopped", "foreign", "failed"]
    probe: Probe
    stopped_pid: int | None = None


def _shutdown_tico_daemon(
    settings: TicoSettings,
    host: str,
    port: int,
    probe: Probe,
    token: str | None = None,
    timeout: float = RELEASE_TIMEOUT,
) -> tuple[bool, int | None]:
    """Ask a Tico daemon to stop gracefully, falling back to the recorded PID."""
    deadline = time.monotonic() + timeout
    # Ask first. A daemon that stops on request runs its own shutdown path and
    # reaps the llama-server it spawned; one we kill leaves that child holding
    # several GB of RAM.
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    # A failure here is expected against a daemon too old to have the endpoint,
    # or one that drops the connection as it exits. Whether the port is
    # actually released is the only answer that matters, and that is the wait.
    with contextlib.suppress(httpx.HTTPError):
        httpx.post(
            f"http://{host}:{port}/api/shutdown",
            headers=headers,
            timeout=PROBE_TIMEOUT,
        )

    if _wait_for_release(host, port, deadline):
        return True, probe.pid

    # It would not go quietly. The record is what lets us stop it anyway, and
    # it only names a process whose identity it can prove.
    stopped = terminate_recorded(settings, timeout=max(1.0, deadline - time.monotonic()))
    if stopped is not None and _wait_for_release(host, port, time.monotonic() + timeout):
        return True, stopped
    return False, None


def stop_daemon(
    settings: TicoSettings,
    host: str,
    port: int,
    token: str | None = None,
    timeout: float = RELEASE_TIMEOUT,
) -> StopResult:
    """Stop whichever Tico daemon is listening on ``port``."""
    probe = probe_port(host, port)
    if probe.kind == "free":
        return StopResult(outcome="not_running", probe=probe)
    if probe.kind == "foreign":
        return StopResult(outcome="foreign", probe=probe)
    stopped, stopped_pid = _shutdown_tico_daemon(
        settings, host, port, probe, token=token, timeout=timeout
    )
    if stopped:
        return StopResult(outcome="stopped", probe=probe, stopped_pid=stopped_pid)
    return StopResult(outcome="failed", probe=probe)


def claim_port(
    settings: TicoSettings,
    host: str,
    port: int,
    token: str | None = None,
    timeout: float = RELEASE_TIMEOUT,
) -> Takeover:
    """Make ``port`` ours, replacing a stale daemon if one holds it.

    Replacement is deliberately narrow. A daemon on the same ``api_version``
    is left running: it serves the same contract, other clients may be mid
    conversation with it, and restarting it would buy nothing. Anything that
    is not provably our daemon is never touched at all.
    """
    probe = probe_port(host, port)
    if probe.kind == "free":
        return Takeover(outcome="free", probe=probe)
    if probe.kind == "foreign":
        return Takeover(outcome="occupied_foreign", probe=probe)
    if not probe.is_stale:
        return Takeover(outcome="occupied_same", probe=probe)

    stopped, stopped_pid = _shutdown_tico_daemon(
        settings, host, port, probe, token=token, timeout=timeout
    )
    if stopped:
        return Takeover(outcome="taken", probe=probe, stopped_pid=stopped_pid)
    return Takeover(outcome="failed", probe=probe)
