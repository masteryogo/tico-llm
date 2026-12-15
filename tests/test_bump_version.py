"""Tests for scripts/bump_version.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bump_version  # noqa: E402


def _seed_manifests(root: Path, version: str = "0.4.0") -> None:
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "tico-llm"\nversion = "{version}"\n',
        encoding="utf-8",
    )
    pkg = root / "desktop" / "package.json"
    pkg.parent.mkdir(parents=True, exist_ok=True)
    pkg.write_text(
        json.dumps({"name": "tico-desktop", "version": version}) + "\n",
        encoding="utf-8",
    )

    tauri = root / "desktop" / "src-tauri" / "tauri.conf.json"
    tauri.parent.mkdir(parents=True, exist_ok=True)
    tauri.write_text(
        json.dumps({"productName": "Tico", "version": version}) + "\n",
        encoding="utf-8",
    )

    cargo = root / "desktop" / "src-tauri" / "Cargo.toml"
    cargo.write_text(
        f'[package]\nname = "tico-desktop"\nversion = "{version}"\n',
        encoding="utf-8",
    )


def test_compute_next_version_bumps() -> None:
    assert bump_version.compute_next_version("0.4.0", "patch") == "0.4.1"
    assert bump_version.compute_next_version("0.4.2", "minor") == "0.5.0"
    assert bump_version.compute_next_version("0.4.2", "major") == "1.0.0"
    assert bump_version.compute_next_version("0.4.0", "v0.5.0-rc1") == "0.5.0-rc1"


def test_compute_next_version_rejects_invalid_target() -> None:
    with pytest.raises(ValueError):
        bump_version.compute_next_version("0.4.0", "nope")


def test_bump_all_updates_every_manifest(tmp_path: Path) -> None:
    _seed_manifests(tmp_path, "0.4.0")
    old, new = bump_version.bump_all(tmp_path, "patch")
    assert (old, new) == ("0.4.0", "0.4.1")
    assert 'version = "0.4.1"' in (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.4.1"' in (
        tmp_path / "desktop" / "src-tauri" / "Cargo.toml"
    ).read_text(encoding="utf-8")
    assert (
        json.loads((tmp_path / "desktop" / "package.json").read_text(encoding="utf-8"))["version"]
        == "0.4.1"
    )
    assert (
        json.loads(
            (tmp_path / "desktop" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
        )["version"]
        == "0.4.1"
    )
