"""In-process tools Tico offers without any external MCP server.

These implement the same :class:`ToolProvider` protocol as the MCP host, so the
registry and loop treat them identically: ``rag_search`` over the user's ingested
documents, ``search_docs`` over offline DevDocs, and -- only when the operator
has configured ``tool_fs_roots`` -- ``read_file``, ``list_directory`` and
``find_file``, all confined to those roots.
"""

from __future__ import annotations

import inspect
import os
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tico_llm.core.rag import LocalRAGEngine, RetrievedChunk
from tico_llm.tools.base import ToolResult, ToolSpec, namespaced
from tico_llm.tools.devdocs import DEVDOCS_PREFIX, docset_matches, is_devdocs_source

Handler = Callable[[dict[str, Any]], Awaitable[ToolResult]]


async def _retrieve_filtered(
    rag: LocalRAGEngine,
    query: str,
    top_k: int,
    keep: Callable[[str], bool],
    pool: int | None = None,
    source_prefix: str | None = None,
) -> list[RetrievedChunk]:
    """Retrieve, then keep only chunks whose source passes ``keep``.

    The filter runs after ranking, so ``pool`` (how many candidates to rank
    before filtering) must be large when ``keep`` is selective: with many
    docsets indexed, the right page can sit well below the top 20 overall.
    """
    kwargs: dict[str, Any] = {"top_k": pool or max(top_k * 4, top_k)}
    if (
        source_prefix is not None
        and "source_prefix" in inspect.signature(rag.retrieve).parameters
    ):
        kwargs["source_prefix"] = source_prefix
    hits = await rag.retrieve(query, **kwargs)
    return [h for h in hits if keep(h.source)][:top_k]


#: Words that carry no meaning in a documentation query. The retrieval ORs every
#: term, so "difference between merge and join" would otherwise rank pages on
#: "between" and "and" alongside the ones about merge and join.
#: Kept as prose rather than a list of quoted strings: SIM905 would spell
#: these 33 words out one by one, which is the same data and much harder to
#: scan when a word has to be added or removed.
_DOC_STOPWORDS = frozenset(
    "a an and are as at be between by can do does for from how in is it of on or "  # noqa: SIM905
    "the to versus vs what when which with work works difference differences".split()
)

_WORD = re.compile(r"[a-z0-9_]+")


def _doc_terms(query: str) -> list[str]:
    """Meaningful, lower-cased terms of a documentation query, in order."""
    seen: set[str] = set()
    terms: list[str] = []
    for word in _WORD.findall(query.lower()):
        if len(word) < 2 or word in _DOC_STOPWORDS or word in seen:
            continue
        seen.add(word)
        terms.append(word)
    return terms


#: Pages returned per search and the size of each excerpt. More pages with less
#: text each: together about what five full chunks used to cost, but with more
#: chances that the right page is among them.
_DOC_RESULTS = 8
_DOC_EXCERPT_CHARS = 500
_DOC_TOP_PAGE_CHARS = 2500
_DOC_TOP_FULL_COUNT = 2


def _excerpt(content: str, terms: list[str], width: int = _DOC_EXCERPT_CHARS) -> str:
    """A ``width``-char slice of ``content`` around the first query term.

    A chunk is up to 900 chars and the match may sit at its end, so cutting the
    start would often drop exactly the sentence that was asked about.
    """
    text = content.strip()
    if len(text) <= width:
        return text
    lowered = text.lower()
    found = [i for i in (lowered.find(t) for t in terms) if i >= 0]
    start = max(0, min(found) - width // 4) if found else 0
    start = min(start, len(text) - width)
    if start > 0:
        # Begin on a word boundary rather than mid-word.
        space = text.find(" ", start)
        start = space + 1 if 0 <= space < start + 40 else start
    end = start + width
    piece = text[start:end]
    if end < len(text):
        cut = piece.rfind(" ")
        piece = piece[: cut if cut > width // 2 else len(piece)]
    return ("…" if start > 0 else "") + piece.strip() + ("…" if end < len(text) else "")


def _rank_doc_pages(
    hits: list[RetrievedChunk], terms: list[str], query: str = ""
) -> list[RetrievedChunk]:
    """One hit per page, pages whose name best matches the query first.

    BM25 sees only a page's text, so a page *about* ``DataFrame.join`` can lose
    to one that merely repeats the word. Exact symbol matches come first, then
    higher term overlap in the title, with shorter titles breaking ties (so
    ``numpy.reshape`` beats ``numpy.ndarray.reshape``).
    """
    best: dict[str, RetrievedChunk] = {}
    for hit in hits:
        best.setdefault(hit.source, hit)
    pages = list(best.values())
    norm_query = query.strip().lower()

    def title_key(hit: RetrievedChunk) -> tuple[int, int, int]:
        title_lower = hit.title.strip().lower()
        tail = re.split(r"[:/#]\s*", title_lower)[-1]
        exact = 1 if norm_query and (tail == norm_query or tail.endswith(f".{norm_query}")) else 0
        words = set(_WORD.findall(title_lower))
        overlap = sum(1 for t in terms if t in words)
        return (-exact, -overlap, len(words))

    return sorted(pages, key=title_key)


def _page_body(rag: LocalRAGEngine, hit: RetrievedChunk, terms: list[str], full: bool) -> str:
    """Return full page text (bounded) for top hits, or a focused excerpt."""
    if not full:
        return _excerpt(hit.content, terms)
    chunks = rag.storage.get_document_chunks(hit.source)
    text = "\n".join(chunks).strip() if chunks else hit.content.strip()
    if len(text) <= _DOC_TOP_PAGE_CHARS:
        return text
    cut = text[:_DOC_TOP_PAGE_CHARS].rfind(" ")
    end = cut if cut > _DOC_TOP_PAGE_CHARS // 2 else _DOC_TOP_PAGE_CHARS
    return text[:end].strip() + "…"


@dataclass
class NativeTool:
    """One in-process tool: a name, its JSON-Schema input, and a handler."""

    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Handler


class NativeProvider:
    """Serves a fixed set of :class:`NativeTool` under one namespace."""

    def __init__(self, name: str, tools: list[NativeTool]) -> None:
        self._name = name
        self._tools = {t.name: t for t in tools}

    @property
    def name(self) -> str:
        return self._name

    async def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name=namespaced(self._name, t.name),
                provider=self._name,
                raw_name=t.name,
                description=t.description,
                input_schema=t.input_schema,
            )
            for t in self._tools.values()
        ]

    async def call_tool(self, spec: ToolSpec, arguments: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(spec.raw_name)
        if tool is None:
            return ToolResult(content=f"Unknown native tool: {spec.raw_name}", is_error=True)
        return await tool.handler(arguments)

    async def aclose(self) -> None:
        return None


def _rag_search_tool(rag: LocalRAGEngine) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(content="rag_search needs a 'query'.", is_error=True)
        top_k = int(args.get("top_k", 5) or 5)
        top_k = max(1, min(top_k, 20))
        # The user's own documents only — exclude indexed DevDocs sets.
        hits = await _retrieve_filtered(
            rag, query, top_k, keep=lambda s: not is_devdocs_source(s)
        )
        if not hits:
            return ToolResult(content="No matching passages in the local documents.")
        blocks = [
            f"[{i}] {h.title} (source: {h.source}, excerpt {h.chunk_index + 1})\n{h.content}"
            for i, h in enumerate(hits, start=1)
        ]
        return ToolResult(content="\n\n---\n\n".join(blocks))

    return NativeTool(
        name="rag_search",
        description=(
            "Search the user's own ingested local documents for passages relevant "
            "to a query. Returns excerpts with their source."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for."},
                "top_k": {
                    "type": "integer",
                    "description": "How many passages to return (1-20).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
        handler=handler,
    )


def _search_docs_tool(rag: LocalRAGEngine) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(content="search_docs needs a 'query'.", is_error=True)
        docset = args.get("docset")
        docset = str(docset).strip() if docset else None

        def keep(source: str) -> bool:
            if not is_devdocs_source(source):
                return False
            return docset is None or docset_matches(source, docset)

        terms = _doc_terms(query)
        source_prefix = f"{DEVDOCS_PREFIX}{docset}" if docset else DEVDOCS_PREFIX
        candidates = await _retrieve_filtered(
            rag,
            " ".join(terms) or query,
            top_k=40,
            keep=keep,
            pool=100,
            source_prefix=source_prefix,
        )
        hits = _rank_doc_pages(candidates, terms, query=query)[:_DOC_RESULTS]
        if not hits:
            scope = f" for docset {docset!r}" if docset else ""
            return ToolResult(
                content=(
                    f"No documentation matches{scope}. If you expected results, the "
                    "DevDocs set may not be indexed yet."
                )
            )
        blocks = [
            f"[{i}] {h.title}\n{_page_body(rag, h, terms, full=i <= _DOC_TOP_FULL_COUNT)}"
            for i, h in enumerate(hits, start=1)
        ]
        return ToolResult(content="\n\n---\n\n".join(blocks))

    return NativeTool(
        name="search_docs",
        description=(
            "Search offline language/framework documentation (DevDocs) for an API, "
            "function, or concept. Always use English technical terms in 'query' "
            "and set 'docset' whenever the user names a library."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Symbol or concise English technical keywords "
                        "(e.g. 'KMeans clustering fit' or 'numpy.reshape')."
                    ),
                },
                "docset": {
                    "type": "string",
                    "description": (
                        "Library name without version, e.g. 'pandas', 'numpy', "
                        "'pytorch', 'scikit_learn', 'react', 'typescript'. "
                        "Provide it whenever the library is known; omit only when unsure."
                    ),
                },
            },
            "required": ["query"],
        },
        handler=handler,
    )


#: Hard caps so a single tool result never floods the model's context window.
_MAX_FILE_CHARS = 20_000
_MAX_DIR_ENTRIES = 200


def resolve_within(raw: str, roots: list[Path]) -> tuple[Path | None, str | None]:
    """Resolve ``raw`` and confirm it sits inside one of ``roots``.

    Returns ``(path, None)`` when allowed, or ``(None, message)`` when the path
    is unreadable or escapes every root. This is defence in depth: the policy
    engine already denies out-of-root paths, but a native tool must never touch
    anything outside its sandbox even if it is ever reached another way.
    """
    try:
        resolved = Path(raw).expanduser().resolve()
    except OSError as exc:
        return None, f"invalid path {raw!r}: {exc}"
    inside = any(resolved == r or resolved.is_relative_to(r) for r in roots)
    if not inside:
        return None, f"path {raw!r} is outside the allowed roots"
    return resolved, None


def _read_file_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        if not raw:
            return ToolResult(content="read_file needs a 'path'.", is_error=True)
        resolved, err = resolve_within(raw, roots)
        if err is not None or resolved is None:
            return ToolResult(content=err or "unresolved path", is_error=True)
        if not resolved.is_file():
            return ToolResult(content=f"Not a file: {raw}", is_error=True)
        try:
            text = resolved.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ToolResult(content=f"Could not read {raw}: {exc}", is_error=True)
        if len(text) > _MAX_FILE_CHARS:
            text = text[:_MAX_FILE_CHARS] + f"\n\n[... truncated at {_MAX_FILE_CHARS} chars]"
        return ToolResult(content=text)

    return NativeTool(
        name="read_file",
        description=(
            "Read a UTF-8 text file from an allowed directory and return its "
            "contents. Confined to the operator's configured roots."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read."}
            },
            "required": ["path"],
        },
        handler=handler,
    )


def _list_directory_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        if not raw:
            return ToolResult(content="list_directory needs a 'path'.", is_error=True)
        resolved, err = resolve_within(raw, roots)
        if err is not None or resolved is None:
            return ToolResult(content=err or "unresolved path", is_error=True)
        if not resolved.is_dir():
            roots_hint = ", ".join(str(r) for r in roots)
            return ToolResult(
                content=f"Not a directory: {raw}. Allowed root directories: {roots_hint}",
                is_error=True,
            )
        try:
            entries = sorted(resolved.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError as exc:
            return ToolResult(content=f"Could not list {raw}: {exc}", is_error=True)
        lines = [f"{e.name}/" if e.is_dir() else e.name for e in entries[:_MAX_DIR_ENTRIES]]
        if len(entries) > _MAX_DIR_ENTRIES:
            lines.append(f"[... {len(entries) - _MAX_DIR_ENTRIES} more entries]")
        return ToolResult(content="\n".join(lines) if lines else "(empty directory)")

    return NativeTool(
        name="list_directory",
        description=(
            "List the entries of a directory inside an allowed root. Directories "
            "are shown with a trailing slash."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the directory."}
            },
            "required": ["path"],
        },
        handler=handler,
    )


#: Caps for find_file so a wide tree never stalls or floods the result. A
#: workspace holding many projects answers "README.md" with dozens of equally
#: plausible paths; handing all of them to a small model is worse than handing
#: it none, so matches are ranked and only the best few are shown.
_FIND_MAX_RESULTS = 12
_FIND_SCAN_LIMIT = 400
_FIND_SKIP_DIRS = frozenset(
    {
        ".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache",
        ".ruff_cache", ".pytest_cache", "dist", "build", "target", ".idea", ".vscode",
    }
)


def _score_match(path: Path, needle: str, hint: str) -> tuple[int, int, int]:
    """Rank a match: hint first, then shallow paths, then exact filenames.

    Sorted ascending, so every component is "smaller is better".
    """
    parts = [part.lower() for part in path.parts]
    hint_rank = 2
    if hint:
        if hint in parts[:-1]:
            hint_rank = 0  # the hint names a directory on the way to the file
        elif any(hint in part for part in parts[:-1]):
            hint_rank = 1
    exact = 0 if path.name.lower() == needle else 1
    return (hint_rank, len(parts), exact)


def _find_file_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        name = str(args.get("name", "")).strip()
        if not name:
            return ToolResult(content="find_file needs a 'name'.", is_error=True)
        needle = name.lower()
        hint = str(args.get("under", "")).strip().lower()

        matches: list[Path] = []
        for root in roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                # Prune heavy/noise directories in place so os.walk never enters them.
                dirnames[:] = [d for d in dirnames if d not in _FIND_SKIP_DIRS]
                for fn in filenames:
                    if needle in fn.lower():
                        matches.append(Path(dirpath) / fn)
                if len(matches) >= _FIND_SCAN_LIMIT:
                    break
            if len(matches) >= _FIND_SCAN_LIMIT:
                break

        if hint:
            narrowed = [m for m in matches if any(hint in part.lower() for part in m.parts[:-1])]
            if narrowed:
                matches = narrowed
        if not matches:
            where = f" under {hint!r}" if hint else ""
            roots_hint = ", ".join(r.name for r in roots if r.is_dir())
            extra = f" Allowed roots: {roots_hint}." if roots_hint else ""
            return ToolResult(
                content=f"No file matching {name!r}{where} in the allowed directories.{extra}"
            )

        matches.sort(key=lambda m: _score_match(m, needle, hint))
        shown = matches[:_FIND_MAX_RESULTS]
        listing = "\n".join(str(m) for m in shown)
        if len(matches) > len(shown):
            listing += (
                f"\n[... {len(matches) - len(shown)} more; pass 'under' with the "
                "project or folder name to narrow this down]"
            )
        return ToolResult(content=listing)

    return NativeTool(
        name="find_file",
        description=(
            "Find files by name inside the allowed directories. Give a filename or "
            "part of one (e.g. 'LICENSE', 'config.py'); returns matching absolute "
            "paths, best first. When the user names a project or folder ('the "
            "README of kanban-safe'), pass it as 'under' so the right file ranks "
            "first. Prefer this over guessing a full path, then read_file an exact "
            "result -- so you never have to spell out a long path yourself."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Filename or part of a filename to search for.",
                },
                "under": {
                    "type": "string",
                    "description": (
                        "Optional project or folder name the file sits in, used to "
                        "rank and filter the matches."
                    ),
                },
            },
            "required": ["name"],
        },
        handler=handler,
    )


_SEARCH_MAX_MATCHES = 25
_SEARCH_CANDIDATE_CAP = 120
_SEARCH_MAX_FILE_BYTES = 512 * 1024
_SEARCH_MAX_LINE_CHARS = 200
_SEARCH_DEF_PREFIXES = (
    "class ",
    "def ",
    "async def ",
    "function ",
    "interface ",
    "type ",
    "struct ",
    "fn ",
    "export class ",
    "export function ",
    "export const ",
)
_SEARCH_TEST_DIRS = frozenset({"tests", "test", "__tests__", "spec"})
_SEARCH_DOC_DIRS = frozenset({"docs", "doc", "documentation"})
_SEARCH_DOC_EXTS = frozenset({".md", ".txt", ".rst", ".json", ".yaml", ".yml"})


def _dir_walk_priority(name: str) -> tuple[int, str]:
    low = name.lower()
    if low in _SEARCH_DOC_DIRS:
        return (2, low)
    if low in _SEARCH_TEST_DIRS:
        return (1, low)
    return (0, low)


def _score_search_hit(path: Path, line_text: str, line_no: int) -> tuple[int, int, int, int]:
    """Rank source definitions ahead of tests and documentation."""
    parts_lower = [p.lower() for p in path.parts[:-1]]
    fname_lower = path.name.lower()
    suffix_lower = path.suffix.lower()

    if any(p in _SEARCH_DOC_DIRS for p in parts_lower) or suffix_lower in _SEARCH_DOC_EXTS:
        tier = 2
    elif (
        any(p in _SEARCH_TEST_DIRS for p in parts_lower)
        or fname_lower.startswith("test_")
        or ".test." in fname_lower
        or ".spec." in fname_lower
    ):
        tier = 1
    else:
        tier = 0

    stripped = line_text.lstrip()
    def_rank = 0 if stripped.startswith(_SEARCH_DEF_PREFIXES) else 1
    return (tier, def_rank, len(path.parts), line_no)


def _search_text_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(content="search_text needs a 'query'.", is_error=True)
        hint = str(args.get("under", "")).strip().lower()
        case_sensitive = bool(args.get("case_sensitive", False))

        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(query, flags)
        except re.error:
            pattern = re.compile(re.escape(query), flags)

        candidates: list[tuple[tuple[int, int, int, int], str]] = []
        scanned = 0
        for root in roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(
                    (d for d in dirnames if d not in _FIND_SKIP_DIRS),
                    key=_dir_walk_priority,
                )
                dir_path = Path(dirpath)
                for fn in filenames:
                    if len(candidates) >= _SEARCH_CANDIDATE_CAP or scanned >= _FIND_SCAN_LIMIT:
                        break
                    fpath = dir_path / fn
                    if hint and not any(hint in part.lower() for part in fpath.parts[:-1]):
                        continue
                    try:
                        if fpath.stat().st_size > _SEARCH_MAX_FILE_BYTES:
                            continue
                        raw_bytes = fpath.read_bytes()
                    except OSError:
                        continue
                    scanned += 1
                    if b"\x00" in raw_bytes[:2048]:
                        continue
                    text = raw_bytes.decode("utf-8", errors="ignore")
                    for line_no, line in enumerate(text.splitlines(), start=1):
                        if pattern.search(line):
                            clipped = line.strip()[:_SEARCH_MAX_LINE_CHARS]
                            score = _score_search_hit(fpath, clipped, line_no)
                            candidates.append((score, f"{fpath}:{line_no}: {clipped}"))
                            if len(candidates) >= _SEARCH_CANDIDATE_CAP:
                                break
                if len(candidates) >= _SEARCH_CANDIDATE_CAP or scanned >= _FIND_SCAN_LIMIT:
                    break
            if len(candidates) >= _SEARCH_CANDIDATE_CAP or scanned >= _FIND_SCAN_LIMIT:
                break

        if not candidates:
            where = f" under {hint!r}" if hint else ""
            roots_hint = ", ".join(r.name for r in roots if r.is_dir())
            extra = f" Allowed roots: {roots_hint}." if roots_hint else ""
            return ToolResult(content=f"No matches for {query!r}{where}.{extra}")

        candidates.sort(key=lambda item: item[0])
        hits = [entry for _, entry in candidates[:_SEARCH_MAX_MATCHES]]
        out = "\n".join(hits)
        if len(candidates) > _SEARCH_MAX_MATCHES:
            out += "\n[... results capped; pass 'under' or a more specific query]"
        return ToolResult(content=out)

    return NativeTool(
        name="search_text",
        description=(
            "Search for a symbol, class, function name, or text pattern inside files "
            "of the user's local workspace (grep). Returns matching 'path:line: text' "
            "entries ranked with source definitions first. Use this for local project "
            "code; answer general conceptual questions directly from knowledge."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Text or regex pattern to search inside files.",
                },
                "under": {
                    "type": "string",
                    "description": "Optional project or folder name to narrow the search.",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Match exact case (default false).",
                },
            },
            "required": ["query"],
        },
        handler=handler,
    )


def build_native_provider(
    rag: LocalRAGEngine, fs_roots: list[Path] | None = None
) -> NativeProvider:
    """Build the built-in 'tico' provider.

    Always offers ``rag_search`` and ``search_docs``. When ``fs_roots`` is set it
    also offers ``read_file``, ``list_directory``, ``find_file`` and
    ``search_text``, plus the read-only Git tools, each confined to those roots.
    With no roots there is no filesystem access at all -- the safe default.
    """
    # Imported here, not at module scope: the Git tools build on NativeTool and
    # on `resolve_within` from this module, so a top-level import would be a
    # cycle. By the time this function runs, this module is fully loaded.
    from tico_llm.tools.git import build_git_tools

    tools = [_rag_search_tool(rag), _search_docs_tool(rag)]
    roots = list(fs_roots or [])
    if roots:
        tools.append(_read_file_tool(roots))
        tools.append(_list_directory_tool(roots))
        tools.append(_find_file_tool(roots))
        tools.append(_search_text_tool(roots))
        # Git needs a work tree on disk, so it lives or dies with the roots
        # exactly as the file tools do.
        tools.extend(build_git_tools(roots))
    return NativeProvider("tico", tools)
