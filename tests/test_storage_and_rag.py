"""Tests for SQLite WAL storage, FTS5 BM25 search, and hybrid local RAG."""

from __future__ import annotations

from pathlib import Path

import pytest

from pocketllm.core.rag import LocalRAGEngine, augment_messages_with_rag, chunk_text
from pocketllm.core.storage import PocketStorage


class FakeEmbeddingRuntime:
    """Deterministic lightweight embeddings mock (zero PyTorch)."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vecs: list[list[float]] = []
        for t in texts:
            low = t.lower()
            vecs.append(
                [
                    1.0 if ("python" in low or "fastapi" in low) else 0.1,
                    1.0 if ("sqlite" in low or "bm25" in low) else 0.1,
                    1.0 if ("swap" in low or "ram" in low) else 0.1,
                ]
            )
        return vecs


def test_conversations_and_messages_crud(tmp_path: Path) -> None:
    store = PocketStorage(tmp_path / "test.db")
    conv = store.create_conversation("Teste RAG")
    store.add_message(conv.id, "user", "Ola!")
    store.add_message(
        conv.id,
        "assistant",
        "Oi!",
        provider="local",
        model="qwen2.5-3b-q4",
        fallback_used=True,
        latency_ms=42.5,
    )

    msgs = store.get_messages(conv.id)
    assert len(msgs) == 2
    assert msgs[1].provider == "local"
    assert msgs[1].fallback_used is True

    assert store.delete_conversation(conv.id) is True
    assert store.get_conversation(conv.id) is None
    assert store.get_messages(conv.id) == []


def test_chunk_text_splits_with_overlap() -> None:
    text = "\n\n".join([f"Paragrafo {i}: " + ("conteudo relevante " * 25) for i in range(6)])
    chunks = chunk_text(text, chunk_size=500, overlap=80)
    assert len(chunks) >= 3
    assert all(len(c) <= 650 for c in chunks)


@pytest.mark.asyncio
async def test_rag_bm25_portuguese_diacritics_and_dedup(tmp_path: Path) -> None:
    store = PocketStorage(tmp_path / "rag.db")
    rag = LocalRAGEngine(store)

    doc_file = tmp_path / "guia.md"
    doc_file.write_text(
        (
            "Configuracao de quantizacao do KV cache em Q4_0 reduz o uso de memoria "
            "e evita swap em PCs de 4 GB RAM."
        ),
        encoding="utf-8",
    )

    first = await rag.ingest_file(doc_file)
    assert first.skipped_unchanged is False
    assert first.document.chunk_count == 1

    # Re-ingesting identical file skips re-chunking
    second = await rag.ingest_file(doc_file)
    assert second.skipped_unchanged is True

    # Query with punctuation and accents must not crash FTS5 and must match
    hits = await rag.retrieve("Como evitar swap na configuração de memória?", top_k=3)
    assert len(hits) == 1
    assert hits[0].method == "bm25"
    assert "Q4_0" in hits[0].content

    augmented = augment_messages_with_rag([{"role": "user", "content": "Como evitar swap?"}], hits)
    assert augmented[0]["role"] == "system"
    assert "guia.md" in augmented[0]["content"]


@pytest.mark.asyncio
async def test_rag_hybrid_rrf_with_optional_embeddings(tmp_path: Path) -> None:
    store = PocketStorage(tmp_path / "hybrid.db")
    rag = LocalRAGEngine(store, local_runtime=FakeEmbeddingRuntime())  # type: ignore[arg-type]

    res1 = await rag.ingest_text("Doc A", "doc://a", "FastAPI com Python assincrono e streaming.")
    res2 = await rag.ingest_text("Doc B", "doc://b", "SQLite FTS5 com ranking BM25 local.")
    assert res1.embedded is True
    assert res2.embedded is True

    hits = await rag.retrieve("Qual banco usa BM25?", top_k=2)
    assert len(hits) >= 1
    assert hits[0].method == "hybrid"
    assert hits[0].title == "Doc B"
