"""Filesystem confinement for daemon endpoints that accept caller-supplied paths.

``POST /api/rag/ingest/path`` reads whatever path it is given. On a loopback
daemon the caller is already a local user and can read those files anyway, so
the default stays permissive. Once the daemon is exposed (and therefore
authenticated), reads are confined to roots the operator opted into via
``TICO_RAG_ROOTS``.
"""

from __future__ import annotations

import os
from pathlib import Path

from tico_llm.core.config import TicoSettings

ROOTS_ENV_VAR = "TICO_RAG_ROOTS"


class PathNotAllowedError(PermissionError):
    """Raised when a requested path falls outside the configured roots."""


def configured_roots(settings: TicoSettings) -> list[Path]:
    """Return the ingestion roots, from settings or ``TICO_RAG_ROOTS``."""
    raw = settings.rag_roots or os.environ.get(ROOTS_ENV_VAR) or ""
    roots: list[Path] = []
    for part in raw.split(os.pathsep):
        part = part.strip()
        if not part:
            continue
        try:
            roots.append(Path(part).expanduser().resolve())
        except OSError:
            continue
    return roots


def resolve_ingest_path(settings: TicoSettings, raw_path: str) -> Path:
    """Resolve ``raw_path`` for ingestion, enforcing root confinement when required.

    Raises:
        PathNotAllowedError: the daemon is exposed and the path is not inside a
            configured root (or no roots were configured at all).
    """
    target = Path(raw_path).expanduser()
    try:
        resolved = target.resolve()
    except OSError as exc:
        raise PathNotAllowedError(f"Cannot resolve path: {raw_path!r}") from exc

    if not settings.require_auth:
        return resolved

    roots = configured_roots(settings)
    if not roots:
        raise PathNotAllowedError(
            "This daemon is reachable over the network, so filesystem ingestion is "
            f"disabled until you allow-list directories via {ROOTS_ENV_VAR}."
        )
    if not any(_is_within(resolved, root) for root in roots):
        allowed = ", ".join(str(r) for r in roots)
        raise PathNotAllowedError(
            f"Path {resolved} is outside the allowed ingestion roots ({allowed})."
        )
    return resolved


def _is_within(candidate: Path, root: Path) -> bool:
    try:
        return candidate == root or candidate.is_relative_to(root)
    except (OSError, ValueError):
        return False
