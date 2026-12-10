"""Removing a model from disk: what it frees, and when it must refuse.

The loaded model is held open by llama-server, and Windows will not delete an
open file, so the route has to refuse first and explain, rather than surface a
system error. Partial downloads count too: a cancelled 14B leaves gigabytes
that no other screen shows.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_server_and_cli import StubLocalRuntime, _build_test_client
from tico_llm.core.catalog import get_model

LOADED = "qwen2.5-3b-q4"  # the stub runtime reports this one as ready
OTHER = "qwen2.5-1.5b-q4"


def _weights(tmp_path: Path, model_id: str, size: int, partial: int = 0) -> Path:
    spec = get_model(model_id)
    assert spec is not None
    path = tmp_path / "models" / spec.hf_filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)
    if partial:
        path.with_suffix(path.suffix + ".part").write_bytes(b"\0" * partial)
    return path


def test_deleting_frees_the_weights_and_the_partial_download(tmp_path: Path) -> None:
    path = _weights(tmp_path, OTHER, 2_000_000, partial=500_000)
    with _build_test_client(tmp_path) as client:
        res = client.delete(f"/api/local/models/{OTHER}")
    assert res.status_code == 200
    assert res.json() == {"model_id": OTHER, "freed_bytes": 2_500_000}
    assert not path.exists()
    assert not path.with_suffix(path.suffix + ".part").exists()


def test_catalog_reports_what_each_model_occupies(tmp_path: Path) -> None:
    _weights(tmp_path, OTHER, 2_000_000, partial=500_000)
    with _build_test_client(tmp_path) as client:
        items = {i["model"]["id"]: i for i in client.get("/api/catalog").json()["items"]}
    assert items[OTHER]["disk_bytes"] == 2_500_000
    assert items[LOADED]["disk_bytes"] == 0


def test_a_loaded_model_is_refused_and_left_alone(tmp_path: Path) -> None:
    path = _weights(tmp_path, LOADED, 2_000_000)
    with _build_test_client(tmp_path) as client:
        res = client.delete(f"/api/local/models/{LOADED}")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "model_in_use"
    assert path.exists()


def test_an_unknown_model_is_a_404(tmp_path: Path) -> None:
    with _build_test_client(tmp_path) as client:
        res = client.delete("/api/local/models/does-not-exist")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "model_not_found"


def test_deleting_something_not_on_disk_frees_nothing(tmp_path: Path) -> None:
    with _build_test_client(tmp_path) as client:
        res = client.delete(f"/api/local/models/{OTHER}")
    assert res.status_code == 200
    assert res.json()["freed_bytes"] == 0


def test_an_embedding_model_in_use_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The embedding server keeps its own weights open, apart from the chat model."""
    path = _weights(tmp_path, "nomic-embed-text-v1.5-q8", 1_000_000)
    monkeypatch.setattr(StubLocalRuntime, "embed_running", True, raising=False)
    with _build_test_client(tmp_path) as client:
        res = client.delete("/api/local/models/nomic-embed-text-v1.5-q8")
    assert res.status_code == 409
    assert path.exists()
