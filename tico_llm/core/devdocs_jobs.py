"""Background indexing of a DevDocs docset, with progress a poller can read.

Indexing a docset is minutes of work: megabytes to download, then thousands of
pages to chunk and insert. An HTTP request cannot hold that open, so the API
starts a job here and the client watches it - the same shape the model download
already uses, where /api/status stays readable because it never takes the
runtime lock.

One job at a time. The work is IO- and CPU-bound against a single SQLite file,
so a second concurrent indexer would contend for the same write lock and make
both slower while doubling the memory held.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from tico_llm.core.errors import describe
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.tools.devdocs import fetch_db_json, index_docset, parse_db_json

JobPhase = Literal["downloading", "indexing", "done", "error", "cancelled"]


@dataclass
class DocsetJob:
    """What a client needs to draw a progress bar and name what is running."""

    slug: str
    label: str
    phase: JobPhase = "downloading"
    downloaded_bytes: int = 0
    total_bytes: int = 0
    entries_done: int = 0
    entries_total: int = 0
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class DocsetIndexer:
    """Runs one docset job and exposes its progress."""

    def __init__(self) -> None:
        self._job: DocsetJob | None = None
        self._task: asyncio.Task[None] | None = None

    @property
    def job(self) -> DocsetJob | None:
        return self._job

    @property
    def busy(self) -> bool:
        """True while a job is still working - a finished job stays readable."""
        return self._task is not None and not self._task.done()

    def start(self, rag: LocalRAGEngine, slug: str, label: str) -> DocsetJob:
        """Begin indexing ``slug``. Raises RuntimeError if one is already running."""
        if self.busy:
            raise RuntimeError("another docset is already being indexed")
        job = DocsetJob(slug=slug, label=label)
        self._job = job
        self._task = asyncio.create_task(self._run(rag, job))
        return job

    def cancel(self) -> bool:
        """Stop the running job. Returns False when there was nothing to stop."""
        if not self.busy or self._task is None:
            return False
        self._task.cancel()
        return True

    async def _run(self, rag: LocalRAGEngine, job: DocsetJob) -> None:
        try:
            # The download is blocking urllib, so it goes to a thread: holding
            # the event loop here would freeze every other request for minutes.
            db = await asyncio.to_thread(self._download, job)
            job.phase = "indexing"
            job.entries_total = sum(1 for _ in parse_db_json(db))

            def progress(done: int, total: int) -> None:
                job.entries_done = done
                job.entries_total = total

            await index_docset(rag, job.slug, db, progress=progress)
            job.phase = "done"
        except asyncio.CancelledError:
            # A cancelled job leaves whatever it already wrote in the index;
            # removing the docset is the user's own, separate action.
            job.phase = "cancelled"
            raise
        except Exception as exc:  # noqa: BLE001 - reported to the client verbatim
            job.phase = "error"
            job.error = describe(exc)
        finally:
            job.finished_at = time.time()

    def _download(self, job: DocsetJob) -> dict[str, str]:
        def on_progress(done: int, total: int) -> None:
            job.downloaded_bytes = done
            job.total_bytes = total

        return fetch_db_json(job.slug, on_progress=on_progress)
