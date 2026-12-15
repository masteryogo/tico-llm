"""Lightweight SQLite + FTS5 (BM25) persistence for conversations and local RAG."""

from __future__ import annotations

import array
import re
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def pack_embedding(vec: list[float]) -> bytes:
    arr = array.array("f", vec)
    return arr.tobytes()


def unpack_embedding(blob: bytes) -> array.array:
    arr = array.array("f")
    arr.frombytes(blob)
    return arr


def sanitize_fts5_query(query: str) -> str:
    """Turn arbitrary user text into a safe FTS5 OR/AND match query without syntax errors."""
    tokens = re.findall(r"[0-9A-Za-zÀ-ÿ_]{2,}", query)
    if not tokens:
        return ""
    # Deduplicate while preserving order, cap to 16 terms for fast BM25 scoring
    seen: set[str] = set()
    unique: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low not in seen:
            seen.add(low)
            unique.append(low)
        if len(unique) >= 16:
            break
    return " OR ".join(f'"{t}"' for t in unique)


class ConversationRecord(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0


class MessageRecord(BaseModel):
    id: int
    conversation_id: str
    role: str
    content: str
    provider: str | None = None
    model: str | None = None
    fallback_used: bool = False
    latency_ms: float | None = None
    created_at: str


class DocumentRecord(BaseModel):
    id: int
    source: str
    title: str
    content_hash: str
    chunk_count: int
    created_at: str


class ChunkMatch(BaseModel):
    chunk_id: int
    document_id: int
    source: str
    title: str
    chunk_index: int
    content: str
    score: float


class PocketStorage:
    """SQLite storage engine with WAL mode and FTS5 BM25 full-text indexing."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL
                        REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    fallback_used INTEGER NOT NULL DEFAULT 0,
                    latency_ms REAL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv
                    ON messages(conversation_id, id);

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL
                        REFERENCES documents(id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_doc
                    ON chunks(document_id, chunk_index);

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    content,
                    content='chunks',
                    content_rowid='id',
                    tokenize='unicode61 remove_diacritics 2'
                );

                CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                    INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, content)
                    VALUES ('delete', old.id, old.content);
                END;

                CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, content)
                    VALUES ('delete', old.id, old.content);
                    INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
                END;
                """
            )

    # --- Conversations ---

    def create_conversation(
        self, title: str = "Nova conversa", conversation_id: str | None = None
    ) -> ConversationRecord:
        cid = conversation_id or str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, title.strip() or "Nova conversa", now, now),
            )
        return ConversationRecord(
            id=cid, title=title.strip() or "Nova conversa", created_at=now, updated_at=now
        )

    def ensure_conversation(self, conversation_id: str, title: str = "Nova conversa") -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if row is None:
                now = _utc_now()
                conn.execute(
                    (
                        "INSERT INTO conversations (id, title, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?)"
                    ),
                    (conversation_id, title[:80] or "Nova conversa", now, now),
                )

    def list_conversations(self, limit: int = 50) -> list[ConversationRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.title, c.created_at, c.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [ConversationRecord(**dict(r)) for r in rows]

    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT c.id, c.title, c.created_at, c.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                WHERE c.id = ?
                GROUP BY c.id
                """,
                (conversation_id,),
            ).fetchone()
        return ConversationRecord(**dict(row)) if row else None

    def rename_conversation(self, conversation_id: str, title: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title.strip() or "Nova conversa", _utc_now(), conversation_id),
            )
            return cur.rowcount > 0

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cur.rowcount > 0

    def delete_all_conversations(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations")
            return cur.rowcount

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        provider: str | None = None,
        model: str | None = None,
        fallback_used: bool = False,
        latency_ms: float | None = None,
    ) -> MessageRecord:
        now = _utc_now()
        self.ensure_conversation(
            conversation_id, title=content[:60] if role == "user" else "Conversa"
        )
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (
                    conversation_id, role, content, provider, model,
                    fallback_used, latency_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    role,
                    content,
                    provider,
                    model,
                    1 if fallback_used else 0,
                    latency_ms,
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            msg_id = int(cur.lastrowid)
        return MessageRecord(
            id=msg_id,
            conversation_id=conversation_id,
            role=role,
            content=content,
            provider=provider,
            model=model,
            fallback_used=fallback_used,
            latency_ms=latency_ms,
            created_at=now,
        )

    def get_messages(self, conversation_id: str, limit: int = 200) -> list[MessageRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, conversation_id, role, content, provider, model,
                       fallback_used, latency_ms, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
        return [
            MessageRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                role=r["role"],
                content=r["content"],
                provider=r["provider"],
                model=r["model"],
                fallback_used=bool(r["fallback_used"]),
                latency_ms=r["latency_ms"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Documents & RAG Chunks ---

    def get_document_by_source(self, source: str) -> DocumentRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                (
                    "SELECT id, source, title, content_hash, chunk_count, created_at "
                    "FROM documents WHERE source = ?"
                ),
                (source,),
            ).fetchone()
        return DocumentRecord(**dict(row)) if row else None

    def upsert_document(
        self,
        source: str,
        title: str,
        content_hash: str,
        chunks: list[str],
        embeddings: list[list[float] | None] | None = None,
    ) -> DocumentRecord:
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM documents WHERE source = ?", (source,)
            ).fetchone()
            if existing is not None:
                doc_id = int(existing["id"])
                conn.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
                conn.execute(
                    """
                    UPDATE documents
                    SET title = ?, content_hash = ?, chunk_count = ?, created_at = ?
                    WHERE id = ?
                    """,
                    (title, content_hash, len(chunks), now, doc_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO documents (source, title, content_hash, chunk_count, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (source, title, content_hash, len(chunks), now),
                )
                doc_id = int(cur.lastrowid)

            for idx, text in enumerate(chunks):
                emb_blob = None
                if embeddings and idx < len(embeddings) and embeddings[idx] is not None:
                    emb_blob = pack_embedding(embeddings[idx])  # type: ignore[arg-type]
                conn.execute(
                    """
                    INSERT INTO chunks (document_id, chunk_index, content, embedding)
                    VALUES (?, ?, ?, ?)
                    """,
                    (doc_id, idx, text, emb_blob),
                )

        return DocumentRecord(
            id=doc_id,
            source=source,
            title=title,
            content_hash=content_hash,
            chunk_count=len(chunks),
            created_at=now,
        )

    def list_documents(self) -> list[DocumentRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, source, title, content_hash, chunk_count, created_at
                FROM documents
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [DocumentRecord(**dict(r)) for r in rows]

    def delete_document(self, document_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            return cur.rowcount > 0

    @staticmethod
    def _like_prefix(prefix: str) -> str:
        """Escape a literal prefix for LIKE, so ``_`` and ``%`` stay literal.

        A DevDocs slug is user-chosen data reaching SQL as a pattern, not a
        value: unescaped, a slug containing ``_`` would match one character of
        anything and could delete a neighbouring docset.
        """
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f"{escaped}%"

    def count_documents_by_prefix(self, prefix: str) -> tuple[int, int]:
        """Return ``(documents, chunks)`` whose source starts with ``prefix``."""
        with self._connect() as conn:
            row = conn.execute(
                (
                    "SELECT COUNT(*) AS docs, COALESCE(SUM(chunk_count), 0) AS chunks "
                    "FROM documents WHERE source LIKE ? ESCAPE '\\'"
                ),
                (self._like_prefix(prefix),),
            ).fetchone()
        return int(row["docs"]), int(row["chunks"])

    def delete_documents_by_prefix(self, prefix: str) -> int:
        """Delete every document whose source starts with ``prefix``.

        Chunks go with them through ON DELETE CASCADE, and the ``chunks_ad``
        trigger keeps the FTS index in step - so a removed docset stops being
        searchable in the same transaction.
        """
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM documents WHERE source LIKE ? ESCAPE '\\'",
                (self._like_prefix(prefix),),
            )
            return cur.rowcount

    def get_document_chunks(self, source: str) -> list[str]:
        """Return every chunk of the document at ``source`` in order."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.content
                FROM chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.source = ?
                ORDER BY c.chunk_index ASC
                """,
                (source,),
            ).fetchall()
        return [str(r["content"]) for r in rows]

    def search_fts(
        self,
        query: str,
        top_k: int = 8,
        source_prefix: str | None = None,
    ) -> list[ChunkMatch]:
        fts_query = sanitize_fts5_query(query)
        if not fts_query:
            return []
        where = "WHERE chunks_fts MATCH ?"
        params: list[Any] = [fts_query]
        if source_prefix is not None:
            where += " AND d.source LIKE ? ESCAPE '\\'"
            params.append(self._like_prefix(source_prefix))
        params.append(top_k)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT c.id AS chunk_id,
                       c.document_id,
                       d.source,
                       d.title,
                       c.chunk_index,
                       c.content,
                       bm25(chunks_fts) AS bm25_rank
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.rowid
                JOIN documents d ON d.id = c.document_id
                {where}
                ORDER BY bm25_rank ASC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        # SQLite bm25() returns negative scores (more negative = better match)
        return [
            ChunkMatch(
                chunk_id=r["chunk_id"],
                document_id=r["document_id"],
                source=r["source"],
                title=r["title"],
                chunk_index=r["chunk_index"],
                content=r["content"],
                score=round(-float(r["bm25_rank"]), 4),
            )
            for r in rows
        ]

    def iter_embedded_chunks(self) -> list[dict[str, Any]]:
        """Return chunks that carry a stored float32 embedding blob."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.id AS chunk_id,
                       c.document_id,
                       d.source,
                       d.title,
                       c.chunk_index,
                       c.content,
                       c.embedding
                FROM chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.embedding IS NOT NULL
                """
            ).fetchall()
        return [dict(r) for r in rows]
