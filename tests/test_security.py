"""Tests for the hardening added when Tico became a public tool."""

from __future__ import annotations

import io
import json
import os
import tarfile
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tico_llm.core.auth import (
    extract_bearer,
    is_loopback_host,
    is_rebinding_candidate,
    load_or_create_token,
    require_auth_for_host,
    tokens_match,
)
from tico_llm.core.config import TicoSettings, save_persisted_config
from tico_llm.core.fsguard import PathNotAllowedError, resolve_ingest_path
from tico_llm.core.local_runtime import _safe_extract_tar, _safe_extract_zip
from tico_llm.core.server import create_app
from tico_llm.core.verify import (
    IntegrityError,
    check_known_digest,
    digest_from_headers,
    normalize_digest,
    sha256_of,
    verify_digest,
)


@pytest.fixture
def settings(tmp_path: Path) -> TicoSettings:
    cfg = TicoSettings(data_dir=tmp_path / "data")
    cfg.ensure_dirs()
    return cfg


# --- auth ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("localhost", True),
        ("0.0.0.0", False),
        ("192.168.1.10", False),
        ("example.com", False),
        ("", False),
    ],
)
def test_is_loopback_host(host: str, expected: bool) -> None:
    assert is_loopback_host(host) is expected


def test_auth_is_required_when_bind_is_exposed() -> None:
    assert require_auth_for_host("0.0.0.0") is True
    assert require_auth_for_host("127.0.0.1") is False


def test_auth_cannot_be_disabled_on_an_exposed_bind() -> None:
    with pytest.raises(ValueError, match="Refusing to disable authentication"):
        require_auth_for_host("0.0.0.0", override=False)


def test_auth_can_be_opted_into_on_loopback() -> None:
    assert require_auth_for_host("127.0.0.1", override=True) is True


def test_token_is_persisted_and_reused(settings: TicoSettings) -> None:
    first = load_or_create_token(settings)
    assert len(first) >= 32
    assert load_or_create_token(settings) == first


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_token_file_is_owner_only(settings: TicoSettings) -> None:
    load_or_create_token(settings)
    mode = (settings.data_dir / "daemon_token").stat().st_mode
    assert mode & 0o077 == 0


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_config_with_api_keys_is_owner_only(settings: TicoSettings) -> None:
    save_persisted_config(settings, {"groq_api_key": "gsk_secret_value_123456"})
    assert settings.config_path.stat().st_mode & 0o077 == 0


def test_extract_bearer_and_constant_time_compare() -> None:
    assert extract_bearer("Bearer abc") == "abc"
    assert extract_bearer("bearer abc") == "abc"
    assert extract_bearer("Basic abc") is None
    assert extract_bearer(None) is None
    assert tokens_match("abc", "abc") is True
    assert tokens_match("abc", "abd") is False
    assert tokens_match("abc", None) is False


def test_rebinding_candidate_only_flags_registrable_names() -> None:
    assert is_rebinding_candidate("evil.example.com") is True
    assert is_rebinding_candidate("testserver") is False
    assert is_rebinding_candidate("localhost") is False
    assert is_rebinding_candidate("127.0.0.1") is False


# --- daemon middleware --------------------------------------------------


def test_daemon_rejects_requests_without_a_token(tmp_path: Path) -> None:
    cfg = TicoSettings(data_dir=tmp_path / "d", host="0.0.0.0", require_auth=True)
    cfg.ensure_dirs()
    client = TestClient(create_app(settings=cfg))

    assert client.get("/health").status_code == 200  # probe stays public
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/config").status_code == 401


def test_daemon_accepts_the_issued_token(tmp_path: Path) -> None:
    cfg = TicoSettings(data_dir=tmp_path / "d", host="0.0.0.0", require_auth=True)
    cfg.ensure_dirs()
    token = load_or_create_token(cfg)
    client = TestClient(create_app(settings=cfg))

    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/config", headers=headers).status_code == 200
    assert client.get("/api/config", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_loopback_daemon_rejects_spoofed_host_header(tmp_path: Path) -> None:
    cfg = TicoSettings(data_dir=tmp_path / "d")
    cfg.ensure_dirs()
    client = TestClient(create_app(settings=cfg))

    assert client.get("/health").status_code == 200
    spoofed = client.get("/health", headers={"Host": "attacker.example.com"})
    assert spoofed.status_code == 421


# --- filesystem confinement ---------------------------------------------


def test_loopback_daemon_allows_any_readable_path(
    settings: TicoSettings, tmp_path: Path
) -> None:
    target = tmp_path / "notes.txt"
    target.write_text("hello", encoding="utf-8")
    assert resolve_ingest_path(settings, str(target)) == target.resolve()


def test_exposed_daemon_refuses_ingestion_without_configured_roots(
    settings: TicoSettings, tmp_path: Path
) -> None:
    settings.require_auth = True
    with pytest.raises(PathNotAllowedError, match="allow-list"):
        resolve_ingest_path(settings, str(tmp_path / "notes.txt"))


def test_exposed_daemon_confines_ingestion_to_roots(
    settings: TicoSettings, tmp_path: Path
) -> None:
    allowed = tmp_path / "docs"
    allowed.mkdir()
    settings.require_auth = True
    settings.rag_roots = str(allowed)

    inside = allowed / "a.txt"
    inside.write_text("x", encoding="utf-8")
    assert resolve_ingest_path(settings, str(inside)) == inside.resolve()

    with pytest.raises(PathNotAllowedError, match="outside the allowed"):
        resolve_ingest_path(settings, str(tmp_path / "secrets.txt"))

    with pytest.raises(PathNotAllowedError, match="outside the allowed"):
        resolve_ingest_path(settings, str(allowed / ".." / "secrets.txt"))


def test_sibling_directory_sharing_a_prefix_is_not_confused(
    settings: TicoSettings, tmp_path: Path
) -> None:
    allowed = tmp_path / "docs"
    allowed.mkdir()
    sibling = tmp_path / "docs-evil"
    sibling.mkdir()
    settings.require_auth = True
    settings.rag_roots = str(allowed)

    with pytest.raises(PathNotAllowedError):
        resolve_ingest_path(settings, str(sibling / "x.txt"))


# --- archive extraction -------------------------------------------------


def test_zip_traversal_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escaped.txt", "pwned")

    target = tmp_path / "out"
    target.mkdir()
    with pytest.raises(RuntimeError, match="Unsafe zip entry"):
        _safe_extract_zip(archive, target)
    assert not (tmp_path / "escaped.txt").exists()


def test_zip_sibling_prefix_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../out-evil/payload.txt", "pwned")

    target = tmp_path / "out"
    target.mkdir()
    with pytest.raises(RuntimeError, match="Unsafe zip entry"):
        _safe_extract_zip(archive, target)
    assert not (tmp_path / "out-evil").exists()


def test_benign_zip_still_extracts(tmp_path: Path) -> None:
    archive = tmp_path / "ok.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("build/llama-server", "binary")

    target = tmp_path / "out"
    target.mkdir()
    _safe_extract_zip(archive, target)
    assert (target / "build" / "llama-server").read_text(encoding="utf-8") == "binary"


def test_tar_escaping_symlink_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "evil.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        link = tarfile.TarInfo("llama-server")
        link.type = tarfile.SYMTYPE
        link.linkname = "../../../../etc/passwd"
        tf.addfile(link)

    target = tmp_path / "out"
    target.mkdir()
    with pytest.raises((RuntimeError, tarfile.TarError, OSError)):
        _safe_extract_tar(archive, target)


def test_tar_traversal_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "evil.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        info = tarfile.TarInfo("../escaped.txt")
        payload = b"pwned"
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))

    target = tmp_path / "out"
    target.mkdir()
    with pytest.raises(RuntimeError, match="Unsafe tar entry"):
        _safe_extract_tar(archive, target)
    assert not (tmp_path / "escaped.txt").exists()


def test_benign_tar_still_extracts(tmp_path: Path) -> None:
    archive = tmp_path / "ok.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        info = tarfile.TarInfo("build/llama-server")
        payload = b"binary"
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))

    target = tmp_path / "out"
    target.mkdir()
    _safe_extract_tar(archive, target)
    assert (target / "build" / "llama-server").read_bytes() == b"binary"


# --- integrity ----------------------------------------------------------


def test_normalize_digest_accepts_common_header_shapes() -> None:
    digest = "a" * 64
    assert normalize_digest(f'"{digest}"') == digest
    assert normalize_digest(f"sha256:{digest.upper()}") == digest
    assert normalize_digest("W/not-a-digest") is None
    assert normalize_digest(None) is None


def test_digest_from_headers_prefers_linked_etag() -> None:
    linked, weak = "b" * 64, "c" * 64
    headers = {"etag": f'"{weak}"', "x-linked-etag": f'"{linked}"'}
    assert digest_from_headers(headers) == linked


def test_verify_digest_discards_a_mismatched_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "model.gguf"
    artifact.write_bytes(b"tampered")
    with pytest.raises(IntegrityError, match="Checksum mismatch"):
        verify_digest(artifact, sha256_of(artifact), "d" * 64, label="model x")
    assert not artifact.exists()


def test_verify_digest_passes_when_expected_matches(tmp_path: Path) -> None:
    artifact = tmp_path / "model.gguf"
    artifact.write_bytes(b"genuine")
    actual = sha256_of(artifact)
    verify_digest(artifact, actual, actual, label="model x")
    assert artifact.exists()


def test_trust_on_first_use_records_then_detects_change(tmp_path: Path) -> None:
    first, second = "e" * 64, "f" * 64
    check_known_digest(tmp_path, "llama.zip", first, label="archive")
    assert json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8")) == {
        "llama.zip": first
    }

    check_known_digest(tmp_path, "llama.zip", first, label="archive")  # unchanged: fine
    with pytest.raises(IntegrityError, match="changed since it was first downloaded"):
        check_known_digest(tmp_path, "llama.zip", second, label="archive")

    check_known_digest(tmp_path, "llama.zip", second, label="archive", allow_unverified=True)
