"""Tests for DevDocs parsing, indexing, and the search_docs native tool."""

from __future__ import annotations

from pathlib import Path

from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.storage import PocketStorage
from tico_llm.tools.base import ToolSpec, namespaced
from tico_llm.tools.devdocs import (
    db_url,
    docset_of,
    download_db_json,
    html_to_text,
    index_docset,
    is_devdocs_source,
    parse_db_json,
    source_for,
)
from tico_llm.tools.native import _excerpt, build_native_provider


def test_html_to_text_strips_tags_and_scripts() -> None:
    html = "<p>Sort the <b>list</b>.</p><script>evil()</script><style>x{}</style>"
    assert html_to_text(html) == "Sort the\nlist\n."


def test_parse_db_json_skips_empty() -> None:
    data = {"a": "<p>hi</p>", "b": "<script>only</script>"}
    out = dict(parse_db_json(data))
    assert "a" in out and out["a"] == "hi"
    assert "b" not in out


def test_source_helpers() -> None:
    src = source_for("python", "library/stdtypes#list.sort")
    assert is_devdocs_source(src)
    assert docset_of(src) == "python"
    assert not is_devdocs_source("/home/user/notes.md")
    assert docset_of("/home/user/notes.md") is None


def _rag(tmp_path: Path) -> LocalRAGEngine:
    storage = PocketStorage(tmp_path / "tico.db")
    return LocalRAGEngine(storage, None)


def _spec(raw: str) -> ToolSpec:
    return ToolSpec(name=namespaced("tico", raw), provider="tico", raw_name=raw)


async def test_index_docset_counts_entries(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    db = {
        "stdtypes#list.sort": "<p>Sort the list in place and return None.</p>",
        "stdtypes#dict.get": "<p>Return the value for key.</p>",
        "empty": "<script>skip</script>",
    }
    count = await index_docset(rag, "python", db)
    assert count == 2


async def test_search_docs_finds_indexed_entry(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(
        rag, "python", {"stdtypes#list.sort": "<p>Sort the list in place and return None.</p>"}
    )
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("search_docs"), {"query": "sort list in place"})
    assert res.is_error is False
    assert "Sort the list in place" in res.content


async def test_search_docs_filters_by_docset(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(rag, "python", {"a": "<p>python sorting routine</p>"})
    await index_docset(rag, "rust", {"b": "<p>rust sorting routine</p>"})
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "sorting routine", "docset": "rust"}
    )
    assert "rust sorting routine" in res.content
    assert "python sorting routine" not in res.content


async def test_search_docs_docset_name_works_without_version(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(rag, "python~3.13", {"a": "<p>python sorting routine</p>"})
    await index_docset(rag, "pandas~3", {"b": "<p>pandas sorting routine</p>"})
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "sorting routine", "docset": "pandas"}
    )
    assert "pandas sorting routine" in res.content
    assert "python sorting routine" not in res.content
    exact = await provider.call_tool(
        _spec("search_docs"), {"query": "sorting routine", "docset": "python~3.13"}
    )
    assert "python sorting routine" in exact.content


async def test_search_docs_finds_entry_buried_below_the_top_hits(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    # Many strong matches in another docset must not push the wanted one out.
    noise = {f"n{i}": "<p>merge merge merge frames data</p>" for i in range(40)}
    await index_docset(rag, "other", noise)
    await index_docset(rag, "pandas~3", {"x": "<p>merge frames data once</p>"})
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "merge frames data", "docset": "pandas"}
    )
    assert "merge frames data once" in res.content


async def test_search_docs_prefers_the_page_named_like_the_query(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(
        rag,
        "pandas~3",
        {
            # Repeats the words, so BM25 alone would put it first.
            "user_guide/misc": "<p>" + "join the frames, join them, join again. " * 6 + "</p>",
            "reference/api/pandas.dataframe.join": "<p>Join columns of another frame.</p>",
        },
    )
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("search_docs"), {"query": "how to join frames"})
    first = res.content.split("\n\n---\n\n")[0]
    assert "pandas.dataframe.join" in first


async def test_search_docs_lists_each_page_once(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    long_page = "<p>" + "merge keys carefully. " * 200 + "</p>"  # several chunks
    await index_docset(rag, "pandas~3", {"reference/api/pandas.merge": long_page})
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("search_docs"), {"query": "merge keys"})
    assert res.content.count("pandas.merge") == 1


async def test_search_docs_ignores_filler_words_in_the_query(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(
        rag,
        "pandas~3",
        {
            "noise": "<p>the difference between and versus of the and between</p>",
            "reference/api/pandas.merge": "<p>Merge frames on keys.</p>",
        },
    )
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "the difference between and merge"}
    )
    first = res.content.split("\n\n---\n\n")[0]
    assert first.startswith("[1] pandas~3: reference/api/pandas.merge")


def test_excerpt_keeps_short_text_whole() -> None:
    assert _excerpt("short text", ["short"]) == "short text"


def test_excerpt_is_centred_on_the_term_not_the_start() -> None:
    text = ("filler words here. " * 40) + "register_buffer adds a buffer. " + ("tail. " * 40)
    out = _excerpt(text, ["register_buffer"], width=200)
    assert "register_buffer" in out
    assert len(out) <= 200 + 2  # width plus the two ellipses
    assert out.startswith("…") and out.endswith("…")


def test_excerpt_without_a_term_falls_back_to_the_start() -> None:
    out = _excerpt("alpha beta gamma " * 60, ["zzz"], width=100)
    assert out.startswith("alpha") and out.endswith("…")


async def test_search_docs_returns_up_to_eight_pages(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    pages = {
        f"reference/api/pandas.f{i}": f"<p>frame operation number {i} on frames</p>"
        for i in range(12)
    }
    await index_docset(rag, "pandas~3", pages)
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("search_docs"), {"query": "frame operation"})
    assert res.content.count("\n\n---\n\n") + 1 == 8


async def test_rag_search_excludes_devdocs(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(rag, "python", {"a": "<p>unique_token_xyz in docs</p>"})
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("rag_search"), {"query": "unique_token_xyz"})
    # The DevDocs entry must not surface via the user-document tool.
    assert "No matching passages" in res.content


class _FakeResp:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def test_db_url_builds_devdocs_path() -> None:
    assert db_url("python~3.12") == (
        "https://documents.devdocs.io/python~3.12/db.json"
    )


def test_download_db_json_writes_file_via_opener(tmp_path: Path) -> None:
    captured: dict[str, str] = {}

    def fake_opener(url: str) -> _FakeResp:
        captured["url"] = url
        return _FakeResp(b'{"page": "<p>hi</p>"}')

    dest = tmp_path / "nested" / "db.json"
    written = download_db_json("rust", dest, opener=fake_opener)
    assert captured["url"] == "https://documents.devdocs.io/rust/db.json"
    assert dest.read_bytes() == b'{"page": "<p>hi</p>"}'
    assert written == len(b'{"page": "<p>hi</p>"}')


async def test_search_docs_prefers_exact_symbol_over_method(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(
        rag,
        "numpy~2.4",
        {
            "reference/generated/numpy.ndarray.reshape": (
                "<p>ndarray.reshape method. "
                "Similar to numpy.reshape numpy.reshape numpy.reshape.</p>"
            ),
            "reference/generated/numpy.reshape": (
                "<p>numpy.reshape(a, shape, order='C') gives a new shape to an array.</p>"
            ),
        },
    )
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "numpy.reshape", "docset": "numpy"}
    )
    first_block = res.content.split("\n\n---\n\n")[0]
    assert first_block.startswith("[1] numpy~2.4: reference/generated/numpy.reshape\n")


async def test_search_docs_returns_full_page_past_500_chars(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    long_params = (
        "numpy.reshape(a, shape, order='C') "
        "Parameters: a : array_like. " + ("detail about shape and order. " * 25)
    )
    body = f"<p>{long_params}</p><p>Returns: reshaped_array : ndarray</p>"
    await index_docset(rag, "numpy~2.4", {"reference/generated/numpy.reshape": body})
    provider = build_native_provider(rag)
    res = await provider.call_tool(
        _spec("search_docs"), {"query": "numpy.reshape", "docset": "numpy"}
    )
    assert "Parameters:" in res.content
    assert "reshaped_array : ndarray" in res.content


async def test_search_fts_filters_by_source_prefix_before_limit(tmp_path: Path) -> None:
    rag = _rag(tmp_path)
    await index_docset(
        rag,
        "other~1",
        {
            "a": "<p>reshape reshape reshape reshape</p>",
            "b": "<p>reshape reshape reshape</p>",
        },
    )
    await index_docset(rag, "numpy~2.4", {"reshape": "<p>reshape array</p>"})
    hits = rag.storage.search_fts("reshape", top_k=2, source_prefix="devdocs:numpy")
    assert len(hits) == 1
    assert hits[0].source.startswith("devdocs:numpy~2.4:")
