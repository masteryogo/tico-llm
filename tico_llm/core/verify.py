"""Integrity verification for downloaded binaries and model weights.

Tico downloads an executable and multi-gigabyte weight files and then runs
them. Three mechanisms guard that pipeline:

* **Pinned digests** - a ``ModelSpec`` may carry a known ``sha256``.
* **Upstream digests** - HuggingFace serves the LFS object's SHA-256 in the
  ``X-Linked-Etag`` header, which we compare against what we actually wrote.
* **Trust on first use** - binaries have no published checksum, so the first
  download's digest is recorded in ``bin/manifest.json`` and a later download
  that differs is reported instead of silently executed.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

MANIFEST_FILENAME = "manifest.json"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CHUNK = 1024 * 1024


class IntegrityError(RuntimeError):
    """Raised when a downloaded artifact does not match its expected digest."""


def is_sha256(value: str | None) -> bool:
    return bool(value) and bool(_SHA256_RE.match(value.strip().strip('"').lower()))


def normalize_digest(value: str | None) -> str | None:
    """Extract a bare lowercase SHA-256 hex digest from a header or config value."""
    if not value:
        return None
    candidate = value.strip().strip('"').lower()
    candidate = candidate.removeprefix("sha256:").removeprefix("sha256-")
    return candidate if is_sha256(candidate) else None


def sha256_of(path: Path) -> str:
    """Stream a file through SHA-256 without loading it into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def digest_from_headers(headers: Any) -> str | None:
    """Pull an upstream SHA-256 out of HuggingFace / CDN response headers."""
    for name in ("x-linked-etag", "etag", "x-amz-meta-sha256"):
        try:
            value = headers.get(name)
        except AttributeError:
            value = None
        found = normalize_digest(value)
        if found:
            return found
    return None


def verify_digest(path: Path, actual: str, expected: str | None, *, label: str) -> None:
    """Raise and remove the artifact when ``actual`` does not match ``expected``."""
    if expected is None or actual == expected:
        return
    path.unlink(missing_ok=True)
    raise IntegrityError(
        f"Checksum mismatch for {label}: expected sha256 {expected}, got {actual}. "
        "The download was discarded. Retry; if it keeps failing, the upstream "
        "artifact may have been tampered with."
    )


def load_manifest(directory: Path) -> dict[str, str]:
    """Read the trust-on-first-use digest record for a directory."""
    path = directory / MANIFEST_FILENAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and is_sha256(v)}


def record_digest(directory: Path, key: str, digest: str) -> None:
    """Persist a digest so a future download of the same artifact can be compared."""
    manifest = load_manifest(directory)
    manifest[key] = digest
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MANIFEST_FILENAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )


def check_known_digest(
    directory: Path,
    key: str,
    actual: str,
    *,
    label: str,
    allow_unverified: bool = False,
) -> None:
    """Compare against a previously recorded digest, recording it on first sight."""
    known = load_manifest(directory).get(key)
    if known is None:
        record_digest(directory, key, actual)
        return
    if known != actual and not allow_unverified:
        raise IntegrityError(
            f"{label} changed since it was first downloaded "
            f"(recorded sha256 {known}, now {actual}). Refusing to execute it. "
            f"Delete {directory / MANIFEST_FILENAME} to accept the new artifact."
        )
