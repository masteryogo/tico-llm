"""Index offline DevDocs documentation sets into Tico's existing FTS5 RAG.

DevDocs ships each documentation set as a ``db.json`` mapping an entry path to
its HTML. We strip the HTML to text and ingest each entry under the source
convention ``devdocs:<slug>:<path>``, so language docs live in the same BM25
index as the user's own documents but stay separable by that prefix.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tico_llm.core.rag import LocalRAGEngine
    from tico_llm.core.storage import PocketStorage

#: Source prefix that marks a chunk as DevDocs content.
DEVDOCS_PREFIX = "devdocs:"

#: Where DevDocs serves each docset's content bundle.
DEVDOCS_DOCUMENTS_BASE = "https://documents.devdocs.io"

#: The catalogue of every docset DevDocs publishes. It answers 302 to a
#: hash-versioned asset, so any client here must follow redirects.
DEVDOCS_INDEX_URL = "https://devdocs.io/docs.json"

#: Nothing bigger than this is downloaded. The largest published set is ~281 MB
#: and would make tens of thousands of rows in a local SQLite index; the ceiling
#: is a guard against that, not a judgement about the content.
MAX_DB_BYTES = 120 * 1024 * 1024

USER_AGENT = "tico-llm"

_SKIP_TAGS = frozenset({"script", "style", "nav"})


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self._parts.append(text)

    def text(self) -> str:
        return "\n".join(self._parts)


def html_to_text(html: str) -> str:
    """Strip HTML tags to readable text, dropping script/style/nav content."""
    parser = _TextExtractor()
    parser.feed(html)
    return parser.text()


def parse_db_json(data: dict[str, str]) -> Iterator[tuple[str, str]]:
    """Yield ``(path, text)`` for each DevDocs entry, skipping empty bodies."""
    for path, html in data.items():
        text = html_to_text(html)
        if text:
            yield path, text


def load_db_json(path: Path) -> dict[str, str]:
    """Load a DevDocs ``db.json`` file from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def db_url(slug: str) -> str:
    """The DevDocs download URL for a docset's ``db.json``."""
    return f"{DEVDOCS_DOCUMENTS_BASE}/{slug}/db.json"


def download_db_json(
    slug: str,
    dest: Path,
    opener: Callable[[str], Any] | None = None,
) -> int:
    """Download a docset's ``db.json`` to ``dest``. Returns bytes written.

    ``opener`` defaults to ``urllib.request.urlopen`` and is injectable for
    tests. The bytes are written as-is; indexing parses them later.
    """
    with (opener or _default_opener)(db_url(slug)) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return len(data)


@dataclass(frozen=True)
class DocsetEntry:
    """One docset as the DevDocs catalogue describes it."""

    slug: str
    name: str
    version: str
    release: str
    db_size: int
    attribution: str

    @property
    def label(self) -> str:
        """Name with its version, the way DevDocs titles it."""
        return f"{self.name} {self.version}".strip()


def parse_docs_index(data: list[dict[str, Any]]) -> list[DocsetEntry]:
    """Map the catalogue payload to entries, skipping anything without a slug."""
    entries: list[DocsetEntry] = []
    for item in data:
        slug = str(item.get("slug") or "").strip()
        if not slug:
            continue
        entries.append(
            DocsetEntry(
                slug=slug,
                name=str(item.get("name") or slug),
                version=str(item.get("version") or ""),
                release=str(item.get("release") or ""),
                db_size=int(item.get("db_size") or 0),
                attribution=str(item.get("attribution") or ""),
            )
        )
    entries.sort(key=lambda e: (e.name.lower(), e.slug))
    return entries


def _default_opener(url: str) -> Any:  # pragma: no cover - real network path
    import urllib.request

    # DevDocs answers 403 to urllib's default "Python-urllib" agent, so every
    # request must introduce itself.
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    )


def fetch_docs_index(opener: Callable[[str], Any] | None = None) -> list[DocsetEntry]:
    """Fetch the DevDocs catalogue. Raises on any network failure.

    This is the one part of Tico that needs the internet: the catalogue is
    never cached to disk, because a stale list would offer docsets that have
    since been renamed or re-released.
    """
    with (opener or _default_opener)(DEVDOCS_INDEX_URL) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse_docs_index(payload)


def fetch_db_json(
    slug: str,
    opener: Callable[[str], Any] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> dict[str, str]:
    """Download a docset's ``db.json`` into memory, reporting bytes as they land.

    Held in memory rather than written to disk: the bytes are parsed once and
    then only the extracted text is kept, so a temporary file would be a second
    copy of something already bounded by MAX_DB_BYTES.
    """
    with (opener or _default_opener)(db_url(slug)) as resp:
        # Content-Length lets an oversized set be refused before a byte of it is
        # read; the loop below re-checks, because the header can lie or be absent.
        total = int(getattr(resp, "headers", {}).get("Content-Length", 0) or 0)
        if total > MAX_DB_BYTES:
            raise ValueError(f"{slug} is {total} bytes, over the {MAX_DB_BYTES} limit")
        buf = bytearray()
        while chunk := resp.read(262144):
            buf.extend(chunk)
            if len(buf) > MAX_DB_BYTES:
                raise ValueError(f"{slug} exceeded the {MAX_DB_BYTES} byte limit")
            if on_progress is not None:
                on_progress(len(buf), total)
    data = json.loads(bytes(buf).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{slug}: db.json is not an object")
    return data


def installed_docsets(storage: PocketStorage) -> dict[str, tuple[int, int]]:
    """Map each indexed docset slug to its ``(documents, chunks)`` count."""
    counts: dict[str, tuple[int, int]] = {}
    for doc in storage.list_documents():
        slug = docset_of(doc.source)
        if slug is None:
            continue
        docs, chunks = counts.get(slug, (0, 0))
        counts[slug] = (docs + 1, chunks + doc.chunk_count)
    return counts


def remove_docset(storage: PocketStorage, slug: str) -> int:
    """Delete every document of a docset. Returns how many were removed."""
    return storage.delete_documents_by_prefix(f"{DEVDOCS_PREFIX}{slug}:")


def source_for(slug: str, path: str) -> str:
    return f"{DEVDOCS_PREFIX}{slug}:{path}"


def is_devdocs_source(source: str) -> bool:
    return source.startswith(DEVDOCS_PREFIX)


def docset_of(source: str) -> str | None:
    """Return the docset slug of a ``devdocs:<slug>:<path>`` source, or None."""
    if not is_devdocs_source(source):
        return None
    rest = source[len(DEVDOCS_PREFIX) :]
    return rest.split(":", 1)[0] or None


def docset_matches(source: str, wanted: str) -> bool:
    """Whether ``source`` belongs to the docset ``wanted``.

    ``wanted`` may be the full slug (``python~3.13``) or the name without a
    version (``python``): a model rarely knows which version is installed.
    """
    slug = docset_of(source)
    if slug is None:
        return False
    return slug == wanted or slug.split("~", 1)[0] == wanted


async def index_docset(
    rag: LocalRAGEngine,
    slug: str,
    db_json: dict[str, str],
    progress: Callable[[int, int], None] | None = None,
) -> int:
    """Ingest every entry of a DevDocs docset. Returns the number ingested."""
    entries = list(parse_db_json(db_json))
    total = len(entries)
    ingested = 0
    for i, (path, text) in enumerate(entries, start=1):
        title = f"{slug}: {path}"
        # BM25 only: see LocalRAGEngine.ingest_text on why a docset is never
        # embedded.
        await rag.ingest_text(
            title=title, source=source_for(slug, path), text=text, embed=False
        )
        ingested += 1
        if progress is not None:
            progress(i, total)
    return ingested
