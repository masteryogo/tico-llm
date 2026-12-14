"""Tests for the DevDocs catalogue, in-memory download, and docset removal.

These cover the online half of the feature. Nothing here touches the network:
every fetch goes through an injected opener, so the suite stays runnable
offline - which is also the state the feature has to degrade into gracefully.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.storage import PocketStorage
from tico_llm.tools.devdocs import (
    MAX_DB_BYTES,
    DocsetEntry,
    fetch_db_json,
    fetch_docs_index,
    index_docset,
    installed_docsets,
    parse_docs_index,
    remove_docset,
    source_for,
)


class _Resp:
    """A urlopen-ish response that read()s in blocks, the way the real one does."""

    def __init__(self, data: bytes, headers: dict[str, str] | None = None) -> None:
        self._data = data
        self._pos = 0
        self.headers = headers or {"Content-Length": str(len(data))}

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunk, self._pos = self._data[self._pos :], len(self._data)
            return chunk
        chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def _storage(tmp_path: Path) -> PocketStorage:
    return PocketStorage(tmp_path / "tico.db")


def _rag(tmp_path: Path) -> LocalRAGEngine:
    return LocalRAGEngine(_storage(tmp_path))


CATALOG_SAMPLE: list[dict[str, Any]] = [
    {
        "name": "Python",
        "slug": "python~3.13",
        "version": "3.13",
        "release": "3.13.0",
        "db_size": 12_000_000,
        "attribution": "&copy; PSF",
    },
    {"name": "Angular", "slug": "angular", "version": "", "release": "22.3.0"},
    {"name": "Broken", "version": "1"},
]


def test_parse_docs_index_sorts_and_drops_slugless_entries() -> None:
    entries = parse_docs_index(CATALOG_SAMPLE)
    assert [e.slug for e in entries] == ["angular", "python~3.13"]
    assert entries[1].db_size == 12_000_000
    # A missing db_size must not become None and break a size comparison.
    assert entries[0].db_size == 0


def test_docset_label_joins_name_and_version() -> None:
    assert DocsetEntry("python~3.13", "Python", "3.13", "", 0, "").label == "Python 3.13"
    # An empty version must not leave a trailing space.
    assert DocsetEntry("angular", "Angular", "", "", 0, "").label == "Angular"


def test_fetch_docs_index_uses_the_catalogue_url() -> None:
    seen: dict[str, str] = {}

    def opener(url: str) -> _Resp:
        seen["url"] = url
        return _Resp(json.dumps(CATALOG_SAMPLE).encode("utf-8"))

    entries = fetch_docs_index(opener=opener)
    assert seen["url"] == "https://devdocs.io/docs.json"
    assert len(entries) == 2


def test_fetch_db_json_reports_progress_and_returns_the_mapping() -> None:
    payload = json.dumps({f"page{i}": "<p>text</p>" for i in range(40)}).encode("utf-8")
    seen: list[tuple[int, int]] = []

    db = fetch_db_json(
        "rust",
        opener=lambda url: _Resp(payload),
        on_progress=lambda done, total: seen.append((done, total)),
    )
    assert len(db) == 40
    assert seen, "progress must be reported at least once"
    assert seen[-1] == (len(payload), len(payload))


def test_fetch_db_json_refuses_an_oversized_declared_length() -> None:
    resp = _Resp(b"{}", headers={"Content-Length": str(MAX_DB_BYTES + 1)})
    with pytest.raises(ValueError, match="over the"):
        fetch_db_json("huge", opener=lambda url: resp)


def test_fetch_db_json_rejects_a_payload_that_is_not_an_object() -> None:
    with pytest.raises(ValueError, match="not an object"):
        fetch_db_json("odd", opener=lambda url: _Resp(b"[1, 2]"))


@pytest.mark.asyncio
async def test_installed_docsets_counts_only_devdocs_sources(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(rag, "python~3.13", {"a": "<p>alpha</p>", "b": "<p>beta</p>"})
    await index_docset(rag, "rust", {"a": "<p>gamma</p>"})
    await rag.ingest_text(title="Mine", source="file:/notes.md", text="my own note")

    counts = installed_docsets(rag.storage)
    assert counts["python~3.13"][0] == 2
    assert counts["rust"][0] == 1
    assert "file:/notes.md" not in counts


@pytest.mark.asyncio
async def test_remove_docset_deletes_only_its_own_and_unindexes_it(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(rag, "python~3.13", {"a": "<p>unique_marker_aaa</p>"})
    await index_docset(rag, "python~3.12", {"a": "<p>unique_marker_bbb</p>"})

    removed = remove_docset(rag.storage, "python~3.13")
    assert removed == 1

    sources = {d.source for d in rag.storage.list_documents()}
    assert source_for("python~3.12", "a") in sources
    assert source_for("python~3.13", "a") not in sources
    # The FTS index must forget it too, or search would return a dead row.
    assert rag.storage.search_fts("unique_marker_aaa") == []
    assert rag.storage.search_fts("unique_marker_bbb") != []


@pytest.mark.asyncio
async def test_index_docset_does_not_embed(tmp_path: Path) -> None:
    """A docset is thousands of pages; embedding them would cost hours."""
    calls: list[list[str]] = []

    class _Runtime:
        async def embed(self, chunks: list[str]) -> list[list[float]]:
            calls.append(chunks)
            return [[0.1] * 4 for _ in chunks]

    rag = LocalRAGEngine(_storage(tmp_path), _Runtime())  # type: ignore[arg-type]
    await index_docset(rag, "python~3.13", {"a": "<p>alpha</p>"})
    assert calls == []

    # A user's own document still embeds: the skip is for bulk docsets only.
    await rag.ingest_text(title="Mine", source="file:/n.md", text="my own note")
    assert calls


# --- HTTP surface -----------------------------------------------------------


def _client(tmp_path: Path) -> Any:
    from fastapi.testclient import TestClient

    from tico_llm.core.config import TicoSettings
    from tico_llm.core.hardware import detect_hardware
    from tico_llm.core.router import HybridRouter
    from tico_llm.core.server import create_app

    settings = TicoSettings(data_dir=tmp_path, routing_mode="local")
    settings.ensure_dirs()
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)
    router = HybridRouter(settings, None, cloud_providers=[])  # type: ignore[arg-type]
    app = create_app(
        settings=settings,
        hardware=detect_hardware(),
        local_runtime=None,  # type: ignore[arg-type]
        router=router,
        storage=storage,
        rag=rag,
    )
    return TestClient(app), rag


def test_catalog_answers_503_with_a_named_code_when_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Offline is the expected state for this one feature, so it must be legible."""
    import tico_llm.core.server as server

    def boom() -> list[DocsetEntry]:
        raise OSError("getaddrinfo failed")

    monkeypatch.setattr(server, "fetch_docs_index", boom)
    client, _ = _client(tmp_path)
    with client:
        resp = client.get("/api/devdocs/catalog")
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "devdocs_offline"


def test_catalog_marks_what_is_already_indexed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    import tico_llm.core.server as server

    monkeypatch.setattr(
        server, "fetch_docs_index", lambda: parse_docs_index(CATALOG_SAMPLE)
    )
    client, rag = _client(tmp_path)
    asyncio.run(index_docset(rag, "python~3.13", {"a": "<p>alpha</p>"}))

    with client:
        items = client.get("/api/devdocs/catalog").json()["items"]
    by_slug = {i["slug"]: i for i in items}
    assert by_slug["python~3.13"]["installed"] is True
    assert by_slug["angular"]["installed"] is False


def test_installed_and_delete_endpoints(tmp_path: Path) -> None:
    import asyncio

    client, rag = _client(tmp_path)
    asyncio.run(index_docset(rag, "rust", {"a": "<p>alpha</p>"}))

    with client:
        listed = client.get("/api/devdocs/installed").json()
        assert listed == [{"slug": "rust", "documents": 1, "chunks": 1}]

        assert client.delete("/api/devdocs/rust").json()["removed"] == 1
        assert client.get("/api/devdocs/installed").json() == []
        # Removing what is not there is a 404, not a silent success.
        assert client.delete("/api/devdocs/rust").status_code == 404


def test_index_endpoint_refuses_a_second_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = _client(tmp_path)
    with client:
        ctx = client.app.state.ctx  # type: ignore[attr-defined]
        ctx.docset_indexer._task = _never_done()
        resp = client.post("/api/devdocs/index", json={"slug": "rust"})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "devdocs_busy"


def _never_done() -> Any:
    class _Task:
        def done(self) -> bool:
            return False

    return _Task()


def test_index_endpoint_rejects_an_empty_slug(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    with client:
        resp = client.post("/api/devdocs/index", json={"slug": "  "})
    assert resp.status_code == 400


def test_a_job_runs_to_done_and_fills_the_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole online path, with only the network replaced."""
    import time

    import tico_llm.core.devdocs_jobs as jobs

    payload = {f"page{i}": f"<p>body {i}</p>" for i in range(5)}
    monkeypatch.setattr(
        jobs, "fetch_db_json", lambda slug, on_progress=None: dict(payload)
    )

    client, rag = _client(tmp_path)
    with client:
        assert client.post("/api/devdocs/index", json={"slug": "rust"}).status_code == 200

        deadline = time.time() + 10
        while time.time() < deadline:
            body = client.get("/api/devdocs/job").json()
            if body["job"]["phase"] in {"done", "error"}:
                break
        assert body["job"]["phase"] == "done", body["job"]["error"]
        assert body["job"]["entries_total"] == 5

        listed = client.get("/api/devdocs/installed").json()
    assert listed == [{"slug": "rust", "documents": 5, "chunks": 5}]
