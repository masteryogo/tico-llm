#!/usr/bin/env python3
"""Fail when the Python package version and the desktop manifests disagree.

``pyproject.toml`` is the single source of truth; ``tico_llm.__version__``
reads it back through package metadata. The Tauri app carries its own version
in three more files that nothing keeps in step, so CI checks them here.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _pyproject_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _json_version(relative: str) -> str | None:
    path = ROOT / relative
    if not path.is_file():
        return None
    return str(json.loads(path.read_text(encoding="utf-8")).get("version", ""))


def _cargo_version(relative: str) -> str | None:
    path = ROOT / relative
    if not path.is_file():
        return None
    match = re.search(r'^version\s*=\s*"([^"]+)"', path.read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else None


def main() -> int:
    expected = _pyproject_version()
    sources = {
        "desktop/package.json": _json_version("desktop/package.json"),
        "desktop/src-tauri/tauri.conf.json": _json_version("desktop/src-tauri/tauri.conf.json"),
        "desktop/src-tauri/Cargo.toml": _cargo_version("desktop/src-tauri/Cargo.toml"),
    }

    mismatches = {name: found for name, found in sources.items() if found not in (None, expected)}
    for name, found in mismatches.items():
        print(f"version mismatch: {name} is {found!r}, pyproject.toml is {expected!r}")

    if mismatches:
        print("\nUpdate the files above (or pyproject.toml) so every manifest agrees.")
        return 1

    print(f"all manifests agree on version {expected}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
