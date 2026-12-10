"""Tests for the built-in native tools (rag_search, search_docs, file tools)."""

from __future__ import annotations

import json
from pathlib import Path

from tico_llm.core.rag import RetrievedChunk
from tico_llm.tools.base import ToolSpec
from tico_llm.tools.loop import ToolLoop
from tico_llm.tools.native import build_native_provider
from tico_llm.tools.policy import ToolPolicy
from tico_llm.tools.registry import ToolRegistry


class FakeRAG:
    def __init__(self, hits: list[RetrievedChunk]) -> None:
        self._hits = hits
        self.queries: list[tuple[str, int]] = []

    async def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        self.queries.append((query, top_k))
        return self._hits


def _chunk(title: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=1,
        document_id=1,
        source=f"/docs/{title}",
        title=title,
        chunk_index=0,
        content=content,
        score=1.0,
    )


async def test_lists_both_native_tools() -> None:
    provider = build_native_provider(FakeRAG([]))
    names = {s.name for s in await provider.list_tools()}
    assert names == {"tico-rag_search", "tico-search_docs"}


def _spec(provider: str, raw: str) -> ToolSpec:
    from tico_llm.tools.base import namespaced

    return ToolSpec(name=namespaced(provider, raw), provider=provider, raw_name=raw)


async def test_rag_search_formats_hits() -> None:
    rag = FakeRAG([_chunk("guide", "the body text")])
    provider = build_native_provider(rag)
    res = await provider.call_tool(_spec("tico", "rag_search"), {"query": "how", "top_k": 3})
    assert res.is_error is False
    assert "guide" in res.content
    assert "the body text" in res.content
    # rag_search over-fetches (top_k*4) then filters out DevDocs sources.
    assert rag.queries == [("how", 12)]


async def test_rag_search_requires_query() -> None:
    provider = build_native_provider(FakeRAG([]))
    res = await provider.call_tool(_spec("tico", "rag_search"), {})
    assert res.is_error is True


async def test_rag_search_no_hits() -> None:
    provider = build_native_provider(FakeRAG([]))
    res = await provider.call_tool(_spec("tico", "rag_search"), {"query": "x"})
    assert res.is_error is False
    assert "No matching passages" in res.content


async def test_search_docs_stub_message() -> None:
    provider = build_native_provider(FakeRAG([]))
    res = await provider.call_tool(_spec("tico", "search_docs"), {"query": "list.sort"})
    assert "indexed yet" in res.content.lower()


async def test_unknown_native_tool() -> None:
    provider = build_native_provider(FakeRAG([]))
    res = await provider.call_tool(_spec("tico", "bogus"), {})
    assert res.is_error is True


# --- Filesystem tools: read_file / list_directory (only with roots) ---


async def test_file_tools_absent_without_roots() -> None:
    """The safe default: no roots configured means no filesystem access at all."""
    provider = build_native_provider(FakeRAG([]))
    names = {s.name for s in await provider.list_tools()}
    assert "tico-read_file" not in names
    assert "tico-list_directory" not in names


async def test_file_tools_present_with_roots(tmp_path: Path) -> None:
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    names = {s.name for s in await provider.list_tools()}
    assert {"tico-read_file", "tico-list_directory"} <= names


async def test_read_file_within_root(tmp_path: Path) -> None:
    target = tmp_path / "hello.txt"
    target.write_text("conteudo real\n", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "read_file"), {"path": str(target)})
    assert res.is_error is False
    assert "conteudo real" in res.content


async def test_read_file_outside_root_denied(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [root])
    res = await provider.call_tool(_spec("tico", "read_file"), {"path": str(outside)})
    assert res.is_error is True
    assert "outside the allowed roots" in res.content


async def test_read_file_missing_is_error(tmp_path: Path) -> None:
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(
        _spec("tico", "read_file"), {"path": str(tmp_path / "nope.txt")}
    )
    assert res.is_error is True
    assert "Not a file" in res.content


async def test_read_file_truncates_large(tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    big.write_text("x" * 50_000, encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "read_file"), {"path": str(big)})
    assert res.is_error is False
    assert "truncated" in res.content


async def test_list_directory(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "list_directory"), {"path": str(tmp_path)})
    assert res.is_error is False
    assert "sub/" in res.content
    assert "a.txt" in res.content


async def test_list_directory_outside_root_denied(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    provider = build_native_provider(FakeRAG([]), [root])
    res = await provider.call_tool(_spec("tico", "list_directory"), {"path": str(tmp_path)})
    assert res.is_error is True
    assert "outside the allowed roots" in res.content


# --- Integration: a real file flows through registry + policy + loop ---


def _call(name: str, args: dict, call_id: str = "c1") -> dict:
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ],
                }
            }
        ]
    }


def _final(text: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


class _Scripted:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.convos: list[list[dict]] = []

    async def __call__(self, messages, tools):  # type: ignore[no-untyped-def]
        self.convos.append([dict(m) for m in messages])
        return self.responses.pop(0)


async def test_read_file_end_to_end_through_loop(tmp_path: Path) -> None:
    """A real file on disk reaches the model through the full stack -- no fake I/O."""
    target = tmp_path / "ci.yml"
    target.write_text("name: CI\njobs: {}\n", encoding="utf-8")

    provider = build_native_provider(FakeRAG([]), [tmp_path])
    registry = ToolRegistry([provider])
    await registry.load()
    policy = ToolPolicy(fs_roots=[tmp_path])  # read inside root -> allow
    loop = ToolLoop(registry, policy)

    model = _Scripted([_call("tico-read_file", {"path": str(target)}), _final("li o arquivo")])
    result = await loop.run([{"role": "user", "content": "leia ci.yml"}], model)

    assert len(result.steps) == 1
    step = result.steps[0]
    assert step.tool == "tico-read_file"
    assert step.access == "read"
    assert step.executed is True
    # The REAL file content was fed back to the model as a tool message.
    tool_msgs = [m for m in model.convos[-1] if m.get("role") == "tool"]
    assert "name: CI" in tool_msgs[0]["content"]
