"""Index offline DevDocs documentation sets into Tico's existing FTS5 RAG.

DevDocs ships each documentation set as a ``db.json`` mapping an entry path to
its HTML. We strip the HTML to text and ingest each entry under the source
convention ``devdocs:<slug>:<path>``, so language docs live in the same BM25
index as the user's own documents but stay separable by that prefix.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tico_llm.core.rag import LocalRAGEngine

#: Source prefix that marks a chunk as DevDocs content.
DEVDOCS_PREFIX = "devdocs:"

#: Where DevDocs serves each docset's content bundle.
DEVDOCS_DOCUMENTS_BASE = "https://documents.devdocs.io"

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
    if opener is None:
        import urllib.request

        def opener(url: str) -> Any:  # pragma: no cover - real network path
            # DevDocs answers 403 to urllib's default "Python-urllib" agent,
            # so the download must introduce itself.
            return urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            )

    with opener(db_url(slug)) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return len(data)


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
        await rag.ingest_text(title=title, source=source_for(slug, path), text=text)
        ingested += 1
        if progress is not None:
            progress(i, total)
    return ingested
