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


# --- find_file: locate by name so the model never spells a long path ---


async def test_find_file_absent_without_roots() -> None:
    provider = build_native_provider(FakeRAG([]))
    names = {s.name for s in await provider.list_tools()}
    assert "tico-find_file" not in names


async def test_find_file_present_with_roots(tmp_path: Path) -> None:
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    names = {s.name for s in await provider.list_tools()}
    assert "tico-find_file" in names


async def test_find_file_finds_by_name(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "LICENSE").write_text("MIT", encoding="utf-8")
    (tmp_path / "other.txt").write_text("x", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "find_file"), {"name": "LICENSE"})
    assert res.is_error is False
    assert "LICENSE" in res.content
    assert "other.txt" not in res.content


async def test_find_file_substring_case_insensitive(tmp_path: Path) -> None:
    (tmp_path / "ci.yml").write_text("name: CI", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "find_file"), {"name": "CI.YML"})
    assert res.is_error is False
    assert "ci.yml" in res.content


async def test_find_file_no_match(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "find_file"), {"name": "nope"})
    assert "No file matching" in res.content


async def test_find_file_skips_heavy_dirs(tmp_path: Path) -> None:
    git = tmp_path / ".git"
    git.mkdir()
    (git / "secret.txt").write_text("x", encoding="utf-8")
    provider = build_native_provider(FakeRAG([]), [tmp_path])
    res = await provider.call_tool(_spec("tico", "find_file"), {"name": "secret"})
    # .git is pruned, so a file inside it is never surfaced.
    assert "No file matching" in res.content


async def test_find_then_read_end_to_end(tmp_path: Path) -> None:
    """find_file returns the real path; the model reads it without spelling a path."""
    target = tmp_path / "pkg" / "LICENSE"
    target.parent.mkdir()
    target.write_text("MIT License\n", encoding="utf-8")

    provider = build_native_provider(FakeRAG([]), [tmp_path])
    registry = ToolRegistry([provider])
    await registry.load()
    loop = ToolLoop(registry, ToolPolicy(fs_roots=[tmp_path]))

    model = _Scripted(
        [
            _call("tico-find_file", {"name": "LICENSE"}),
            _call("tico-read_file", {"path": str(target)}, call_id="c2"),
            _final("it is MIT"),
        ]
    )
    result = await loop.run([{"role": "user", "content": "leia o LICENSE"}], model)
    assert [s.tool for s in result.steps] == ["tico-find_file", "tico-read_file"]
    assert all(s.executed for s in result.steps)
    # The find step handed the real absolute path back to the model.
    find_tool_msg = next(m for m in model.convos[1] if m.get("role") == "tool")
    assert str(target) in find_tool_msg["content"]


async def test_find_file_under_hint_picks_the_right_project(tmp_path) -> None:
    """A workspace of many projects answers 'README.md' dozens of times."""
    from tico_llm.tools.native import _find_file_tool

    for project in ("kanban-safe", "consultsafe-web", "telemedicina"):
        d = tmp_path / "MedSafe" / project
        d.mkdir(parents=True)
        (d / "README.md").write_text(project, encoding="utf-8")

    tool = _find_file_tool([tmp_path])
    result = await tool.handler({"name": "README.md", "under": "kanban-safe"})
    assert "kanban-safe" in result.content
    assert "consultsafe-web" not in result.content


async def test_find_file_ranks_shallow_paths_first(tmp_path) -> None:
    """Without a hint the nearest file is the likeliest one meant."""
    from tico_llm.tools.native import _find_file_tool

    near = tmp_path / "proj"
    far = tmp_path / "proj" / "vendor" / "dep" / "inner"
    near.mkdir(parents=True)
    far.mkdir(parents=True)
    (near / "README.md").write_text("near", encoding="utf-8")
    (far / "README.md").write_text("far", encoding="utf-8")

    tool = _find_file_tool([tmp_path])
    lines = (await tool.handler({"name": "README.md"})).content.splitlines()
    assert "vendor" not in lines[0]


async def test_find_file_caps_what_it_shows(tmp_path) -> None:
    """Flooding a small model with paths is worse than giving it none."""
    from tico_llm.tools.native import _FIND_MAX_RESULTS, _find_file_tool

    for i in range(_FIND_MAX_RESULTS + 8):
        d = tmp_path / f"p{i}"
        d.mkdir()
        (d / "notes.md").write_text("x", encoding="utf-8")

    tool = _find_file_tool([tmp_path])
    content = (await tool.handler({"name": "notes.md"})).content
    assert content.count("notes.md") <= _FIND_MAX_RESULTS
    assert "more" in content


async def test_search_text_finds_symbol_skips_binary_and_respects_under(tmp_path: Path) -> None:
    proj = tmp_path / "demo"
    proj.mkdir()
    (proj / "context.py").write_text(
        "class ContextBudgetManager:\n    pass\n", encoding="utf-8"
    )
    (proj / "binary.bin").write_bytes(b"\x00\x01ContextBudgetManager\x00")
    other = tmp_path / "other"
    other.mkdir()
    (other / "note.txt").write_text("ContextBudgetManager mentioned here\n", encoding="utf-8")

    reg = ToolRegistry([build_native_provider(FakeRAG([]), [tmp_path])])
    await reg.load()
    res = await reg.call("tico-search_text", {"query": "ContextBudgetManager", "under": "demo"})
    assert not res.is_error
    assert "context.py:1:" in res.content
    assert "binary.bin" not in res.content
    assert "other" not in res.content


async def test_list_directory_error_hints_allowed_roots(tmp_path: Path) -> None:
    reg = ToolRegistry([build_native_provider(FakeRAG([]), [tmp_path])])
    await reg.load()
    res = await reg.call("tico-list_directory", {"path": str(tmp_path / "nope")})
    assert res.is_error
    assert "Allowed root directories" in res.content


async def test_search_text_ranks_source_definition_above_tests_and_docs(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text(
        "Mention of ContextBudgetManager in docs\n", encoding="utf-8"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_ctx.py").write_text(
        "from pkg.context import ContextBudgetManager\n", encoding="utf-8"
    )
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "context.py").write_text(
        "class ContextBudgetManager:\n    pass\n", encoding="utf-8"
    )

    reg = ToolRegistry([build_native_provider(FakeRAG([]), [tmp_path])])
    await reg.load()
    res = await reg.call("tico-search_text", {"query": "ContextBudgetManager"})
    assert not res.is_error
    lines = res.content.splitlines()
    assert len(lines) >= 3
    assert "pkg" in lines[0] and "context.py:1:" in lines[0]
