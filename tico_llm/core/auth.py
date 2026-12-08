"""Bearer-token authentication for the Tico daemon.

The daemon exposes endpoints that read local files, spawn processes and store
API keys. Binding it to a non-loopback address therefore requires a token:
``require_auth_for_host`` encodes that rule, and the token itself lives in a
``0600`` file under the data directory so it never transits argv or the
environment by default.
"""

from __future__ import annotations

import ipaddress
import os
import secrets
import stat
from pathlib import Path

from tico_llm.core.config import TicoSettings

TOKEN_FILENAME = "daemon_token"
TOKEN_ENV_VAR = "TICO_AUTH_TOKEN"
_LOOPBACK_NAMES = {"localhost", "localhost.localdomain"}


def is_loopback_host(host: str) -> bool:
    """Return True when ``host`` can only be reached from this machine."""
    candidate = (host or "").strip().strip("[]").lower()
    if not candidate:
        return False
    if candidate in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(candidate).is_loopback
    except ValueError:
        return False


def is_rebinding_candidate(hostname: str) -> bool:
    """Return True when a Host header could come from a DNS-rebinding attack.

    Rebinding needs a registrable domain the attacker controls and points at
    ``127.0.0.1``. Unqualified names (``testserver``, ``my-laptop``) cannot be
    registered publicly, so only dotted non-loopback names are suspicious.
    """
    candidate = (hostname or "").strip().strip("[]").lower()
    if not candidate or is_loopback_host(candidate):
        return False
    return "." in candidate


def require_auth_for_host(host: str, override: bool | None = None) -> bool:
    """Decide whether the daemon must demand a token for the given bind host.

    ``override`` comes from an explicit ``--auth/--no-auth`` flag and wins,
    except that auth can never be disabled on a non-loopback bind.
    """
    exposed = not is_loopback_host(host)
    if override is None:
        return exposed
    if exposed and not override:
        raise ValueError(
            f"Refusing to disable authentication while binding to {host!r}: "
            "the daemon can read local files and spawn processes. "
            "Bind to 127.0.0.1 instead, or keep authentication enabled."
        )
    return override


def token_path(settings: TicoSettings) -> Path:
    return settings.data_dir / TOKEN_FILENAME


def _write_private(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if os.name != "nt":
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def load_or_create_token(settings: TicoSettings) -> str:
    """Return the daemon token, generating and persisting one on first use."""
    env_token = os.environ.get(TOKEN_ENV_VAR)
    if env_token:
        return env_token.strip()

    path = token_path(settings)
    if path.is_file():
        existing = path.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    token = secrets.token_urlsafe(32)
    _write_private(path, token + "\n")
    return token


def read_token(settings: TicoSettings) -> str | None:
    """Return the token a local client should present, without creating one."""
    env_token = os.environ.get(TOKEN_ENV_VAR)
    if env_token:
        return env_token.strip()
    path = token_path(settings)
    if path.is_file():
        return path.read_text(encoding="utf-8").strip() or None
    return None


def extract_bearer(header_value: str | None) -> str | None:
    """Parse an ``Authorization: Bearer <token>`` header value."""
    if not header_value:
        return None
    scheme, _, value = header_value.partition(" ")
    if scheme.lower() != "bearer":
        return None
    return value.strip() or None


def tokens_match(expected: str, presented: str | None) -> bool:
    """Compare tokens in constant time."""
    if not presented:
        return False
    return secrets.compare_digest(expected, presented)
