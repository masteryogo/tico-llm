"""Lightweight local RAG: SQLite FTS5 (BM25) + optional llama-server embeddings (no PyTorch)."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from tico_llm.core.local_runtime import LocalLlamaRuntime
from tico_llm.core.locale import active_locale
from tico_llm.core.storage import (
    ChunkMatch,
    DocumentRecord,
    PocketStorage,
    unpack_embedding,
)

SUPPORTED_TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".rst",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".rs",
    ".go",
    ".c",
    ".cpp",
    ".h",
    ".sql",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".html",
    ".xml",
    ".log",
    ".env.example",
}


class RetrievedChunk(BaseModel):
    chunk_id: int
    document_id: int
    source: str
    title: str
    chunk_index: int
    content: str
    score: float
    method: Literal["bm25", "hybrid"] = "bm25"


class IngestResult(BaseModel):
    document: DocumentRecord
    skipped_unchanged: bool = False
    embedded: bool = False


def extract_text_from_file(path: Path) -> str:
    """Read plain-text/code files or PDFs (via optional pypdf) without heavy ML dependencies."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "To index PDFs, install the light extra: pip install 'tico-llm[docs]'"
            ) from exc
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())

    if ext in SUPPORTED_TEXT_EXTENSIONS or ext == "":
        return path.read_text(encoding="utf-8", errors="replace")

    raise ValueError(f"Unsupported file type for RAG ingestion: {ext}")


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    """Paragraph-aware overlapping text splitter tuned for small-context local models."""
    cleaned = re.sub(r"\r\n?", "\n", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    chunks: list[str] = []
    current = ""

    def _flush(buf: str) -> None:
        buf = buf.strip()
        if buf:
            chunks.append(buf)

    for para in paragraphs:
        if len(para) > chunk_size:
            # Break long paragraph on sentence/whitespace boundaries
            if current:
                _flush(current)
                current = ""
            start = 0
            while start < len(para):
                end = min(len(para), start + chunk_size)
                if end < len(para):
                    space_idx = para.rfind(" ", start + chunk_size // 2, end)
                    if space_idx > start:
                        end = space_idx
                piece = para[start:end].strip()
                if piece:
                    chunks.append(piece)
                if end >= len(para):
                    break
                start = max(start + 1, end - overlap)
            continue

        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            _flush(current)
            tail = current[-overlap:].strip() if overlap > 0 and len(current) > overlap else ""
            current = f"{tail}\n\n{para}".strip() if tail else para

    if current:
        _flush(current)

    return chunks


def cosine_similarity(a: list[float] | Any, b: list[float] | Any) -> float:
    """Pure-Python cosine similarity (microseconds per vector, zero numpy/torch needed)."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b, strict=False):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return (dot / denom) if denom > 1e-12 else 0.0


class LocalRAGEngine:
    """Document indexer and hybrid BM25 + optional embedding retriever."""

    def __init__(
        self,
        storage: PocketStorage,
        local_runtime: LocalLlamaRuntime | None = None,
    ) -> None:
        self.storage = storage
        self.local_runtime = local_runtime

    async def ingest_text(
        self,
        title: str,
        source: str,
        text: str,
        chunk_size: int = 900,
        overlap: int = 150,
        embed: bool = True,
    ) -> IngestResult:
        """Ingest text as one document.

        ``embed=False`` indexes for BM25 only. Bulk sources - a DevDocs set is
        thousands of pages - would otherwise run the local embedding model once
        per chunk, which costs hours and buys nothing: that search path filters
        by source after ranking and never reads a vector.
        """
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        existing = self.storage.get_document_by_source(source)
        if existing and existing.content_hash == content_hash:
            return IngestResult(document=existing, skipped_unchanged=True, embedded=False)

        chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
        if not chunks:
            raise ValueError("Document is empty after text extraction.")

        embeddings: list[list[float] | None] | None = None
        embedded = False
        if embed and self.local_runtime is not None:
            vecs = await self.local_runtime.embed(chunks)
            if vecs and len(vecs) == len(chunks):
                embeddings = list(vecs)
                embedded = True

        doc = self.storage.upsert_document(
            source=source,
            title=title,
            content_hash=content_hash,
            chunks=chunks,
            embeddings=embeddings,
        )
        return IngestResult(document=doc, skipped_unchanged=False, embedded=embedded)

    async def ingest_file(self, path: Path) -> IngestResult:
        resolved = path.expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"File not found: {resolved}")
        text = extract_text_from_file(resolved)
        return await self.ingest_text(
            title=resolved.name,
            source=str(resolved),
            text=text,
        )

    async def ingest_directory(self, directory: Path, recursive: bool = True) -> list[IngestResult]:
        resolved = directory.expanduser().resolve()
        if not resolved.is_dir():
            raise NotADirectoryError(f"Directory not found: {resolved}")

        pattern = "**/*" if recursive else "*"
        results: list[IngestResult] = []
        for path in sorted(resolved.glob(pattern)):
            if not path.is_file():
                continue
            if any(
                part.startswith(".") or part in {"node_modules", "__pycache__", "target"}
                for part in path.parts
            ):
                continue
            if (
                path.suffix.lower() not in SUPPORTED_TEXT_EXTENSIONS
                and path.suffix.lower() != ".pdf"
            ):
                continue
            try:
                results.append(await self.ingest_file(path))
            except Exception:
                continue
        return results

    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        source_prefix: str | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant chunks using FTS5 BM25 and optional Reciprocal Rank Fusion."""
        bm25_hits: list[ChunkMatch] = self.storage.search_fts(
            query,
            top_k=max(top_k * 3, 12),
            source_prefix=source_prefix,
        )

        query_vec: list[float] | None = None
        if self.local_runtime is not None:
            vecs = await self.local_runtime.embed([query])
            if vecs:
                query_vec = vecs[0]

        dense_rows = self.storage.iter_embedded_chunks() if query_vec is not None else []
        if source_prefix is not None and dense_rows:
            dense_rows = [
                r for r in dense_rows if str(r["source"]).startswith(source_prefix)
            ]
        if not query_vec or not dense_rows:
            return [
                RetrievedChunk(
                    chunk_id=h.chunk_id,
                    document_id=h.document_id,
                    source=h.source,
                    title=h.title,
                    chunk_index=h.chunk_index,
                    content=h.content,
                    score=h.score,
                    method="bm25",
                )
                for h in bm25_hits[:top_k]
            ]

        # Dense similarity ranking
        dense_scored: list[tuple[float, dict[str, Any]]] = []
        for row in dense_rows:
            vec = unpack_embedding(row["embedding"])
            sim = cosine_similarity(query_vec, vec)
            dense_scored.append((sim, row))
        dense_scored.sort(key=lambda pair: pair[0], reverse=True)
        dense_top = dense_scored[: max(top_k * 3, 12)]

        # Reciprocal Rank Fusion (k=60)
        rrf_k = 60.0
        scores: dict[int, float] = {}
        records: dict[int, dict[str, Any]] = {}

        for rank, hit in enumerate(bm25_hits, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
            records[hit.chunk_id] = hit.model_dump()

        for rank, (_sim, row) in enumerate(dense_top, start=1):
            cid = int(row["chunk_id"])
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k + rank)
            if cid not in records:
                records[cid] = {
                    "chunk_id": cid,
                    "document_id": row["document_id"],
                    "source": row["source"],
                    "title": row["title"],
                    "chunk_index": row["chunk_index"],
                    "content": row["content"],
                }

        ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:top_k]
        return [
            RetrievedChunk(
                chunk_id=records[cid]["chunk_id"],
                document_id=records[cid]["document_id"],
                source=records[cid]["source"],
                title=records[cid]["title"],
                chunk_index=records[cid]["chunk_index"],
                content=records[cid]["content"],
                score=round(scores[cid], 5),
                method="hybrid",
            )
            for cid in ranked_ids
        ]


#: What the model is told to do with retrieved chunks, per interface locale.
#: This also fixes the language it answers in: the instruction is the only part
#: of the prompt the user never writes, so a Portuguese-only instruction made
#: every Tico answer Portuguese regardless of who was asking.
_RAG_INSTRUCTION: dict[str, str] = {
    "en": (
        "Use the excerpts below, taken from the user's local documents, to answer "
        "accurately. Cite the source when you use an excerpt."
    ),
    "pt-BR": (
        "Use os trechos abaixo, retirados dos documentos locais do usuário, para "
        "responder com precisão. Cite a fonte quando usar um trecho."
    ),
}

# How the retrieval instruction ends decides what the model does when the
# excerpts miss. Without tools, giving up is the honest answer. With tools, the
# same sentence is a dead end: it tells the model to stop one step before the
# tool that would have found the answer -- and retrieval misses often, since a
# question about the project's LICENSE happily matches an indexed GNU licence.
_RAG_CLOSING: dict[str, str] = {
    "en": "If the answer is not in the documents, say so plainly.",
    "pt-BR": "Se a resposta não estiver nos documentos, diga isso claramente.",
}
_RAG_CLOSING_WITH_TOOLS: dict[str, str] = {
    "en": (
        "These excerpts are a starting point, not a boundary. If the answer is "
        "not among them, use the available tools to look for it -- read the "
        "file, list the directory, search again -- and only say you could not "
        "find it after the tools have come up empty."
    ),
    "pt-BR": (
        "Estes trechos são um ponto de partida, não um limite. Se a resposta não "
        "estiver neles, use as ferramentas disponíveis para procurá-la -- leia o "
        "arquivo, liste o diretório, busque de novo -- e só diga que não "
        "encontrou depois que as ferramentas não tiverem achado nada."
    ),
}

#: Labels of the citation header, kept beside the instruction so the model is
#: asked to cite in the same language the header is written in.
_RAG_SOURCE_LABEL: dict[str, dict[str, str]] = {
    "en": {"source": "Source", "excerpt": "excerpt"},
    "pt-BR": {"source": "Fonte", "excerpt": "trecho"},
}


def augment_messages_with_rag(
    messages: list[dict[str, Any]],
    chunks: list[RetrievedChunk],
    *,
    tools_available: bool = False,
) -> list[dict[str, Any]]:
    """Inject retrieved local document excerpts into the system prompt cleanly."""
    if not chunks:
        return messages

    labels = _RAG_SOURCE_LABEL[active_locale()]
    context_blocks = [
        f"[{labels['source']} {i}: {c.title} ({labels['excerpt']} {c.chunk_index + 1})]\n"
        f"{c.content}"
        for i, c in enumerate(chunks, start=1)
    ]
    locale = active_locale()
    closing = (
        _RAG_CLOSING_WITH_TOOLS[locale] if tools_available else _RAG_CLOSING[locale]
    )
    rag_instruction = (
        f"{_RAG_INSTRUCTION[locale]} {closing}"
        + "\n\n"
        + "\n\n---\n\n".join(context_blocks)
    )

    updated = [dict(m) for m in messages]
    if updated and updated[0].get("role") == "system":
        updated[0]["content"] = f"{updated[0].get('content', '')}\n\n{rag_instruction}".strip()
    else:
        updated.insert(0, {"role": "system", "content": rag_instruction})
    return updated
