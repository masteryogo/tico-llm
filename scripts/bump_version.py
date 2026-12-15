#!/usr/bin/env python3
"""Bump the project version across pyproject.toml and all desktop manifests."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$")


def compute_next_version(current: str, target: str) -> str:
    """Return the next version given ``current`` and a bump kind or explicit semver."""
    match = _SEMVER_RE.match(current.strip())
    if not match:
        raise ValueError(f"Unsupported current version: {current!r}")
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))

    if target == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if target == "minor":
        return f"{major}.{minor + 1}.0"
    if target == "major":
        return f"{major + 1}.0.0"

    cleaned = target.strip().lstrip("v")
    if not _SEMVER_RE.match(cleaned):
        raise ValueError(
            f"Invalid target {target!r}: use 'patch', 'minor', 'major', or X.Y.Z"
        )
    return cleaned


def _replace_toml_version(path: Path, new_version: str) -> None:
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(version\s*=\s*)"[^"]+"',
        rf'\g<1>"{new_version}"',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise RuntimeError(f"Could not find version field in {path}")
    path.write_text(updated, encoding="utf-8")


def _replace_json_version(path: Path, new_version: str) -> None:
    if not path.is_file():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    data["version"] = new_version
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def bump_all(root: Path, target: str) -> tuple[str, str]:
    """Update every versioned manifest under ``root`` and return ``(old, new)``."""
    pyproject = root / "pyproject.toml"
    current = str(tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"])
    next_version = compute_next_version(current, target)

    _replace_toml_version(pyproject, next_version)
    cargo = root / "desktop" / "src-tauri" / "Cargo.toml"
    if cargo.is_file():
        _replace_toml_version(cargo, next_version)
    _replace_json_version(root / "desktop" / "package.json", next_version)
    _replace_json_version(root / "desktop" / "src-tauri" / "tauri.conf.json", next_version)
    return current, next_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target",
        help="Bump kind ('patch', 'minor', 'major') or explicit version (e.g. 0.4.1).",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root.")
    parser.add_argument(
        "--porcelain",
        action="store_true",
        help="Print only the resulting version number.",
    )
    args = parser.parse_args(argv)

    old, new = bump_all(args.root, args.target)
    if args.porcelain:
        print(new)
    else:
        print(f"{old} -> {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
