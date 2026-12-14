"""Tests for the tool registry: aggregation, collisions, dispatch, isolation."""

from __future__ import annotations

from typing import Any

from tico_llm.core.config import MCPServerConfig, TicoSettings
from tico_llm.tools.base import ToolResult, ToolSpec
from tico_llm.tools.registry import ToolRegistry, build_registry


class FakeProvider:
    def __init__(self, name: str, specs: list[ToolSpec], fail: bool = False) -> None:
        self._name = name
        self._specs = specs
        self._fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.closed = False

    @property
    def name(self) -> str:
        return self._name

    async def list_tools(self) -> list[ToolSpec]:
        if self._fail:
            raise RuntimeError("boom")
        return self._specs

    async def call_tool(self, spec: ToolSpec, arguments: dict[str, Any]) -> ToolResult:
        self.calls.append((spec.raw_name, arguments))
        return ToolResult(content=f"{self._name}:{spec.raw_name}")

    async def aclose(self) -> None:
        self.closed = True


def _spec(name: str, provider: str = "p", raw: str | None = None) -> ToolSpec:
    return ToolSpec(name=name, provider=provider, raw_name=raw or name)


async def test_aggregates_and_renders_openai_tools() -> None:
    reg = ToolRegistry(
        [
            FakeProvider("fs", [_spec("fs-read_file", "fs", "read_file")]),
            FakeProvider("git", [_spec("git-log", "git", "log")]),
        ]
    )
    await reg.load()
    assert {s.name for s in reg.specs()} == {"fs-read_file", "git-log"}
    tools = reg.openai_tools()
    assert all(t["type"] == "function" for t in tools)


async def test_dispatch_to_owning_provider() -> None:
    fs = FakeProvider("fs", [_spec("fs-read_file", "fs", "read_file")])
    reg = ToolRegistry([fs])
    await reg.load()
    res = await reg.call("fs-read_file", {"path": "x"})
    assert res.content == "fs:read_file"
    assert fs.calls == [("read_file", {"path": "x"})]


async def test_unknown_tool_is_error() -> None:
    reg = ToolRegistry([])
    await reg.load()
    res = await reg.call("nope", {})
    assert res.is_error is True


async def test_name_collision_gets_suffixed() -> None:
    reg = ToolRegistry(
        [
            FakeProvider("a", [_spec("dup", "a", "x")]),
            FakeProvider("b", [_spec("dup", "b", "y")]),
        ]
    )
    await reg.load()
    names = sorted(s.name for s in reg.specs())
    assert names == ["dup", "dup-2"]
    # Each resolves to a distinct provider.
    assert reg.resolve("dup")[0].name == "a"
    assert reg.resolve("dup-2")[0].name == "b"


async def test_failing_provider_is_isolated() -> None:
    good = FakeProvider("good", [_spec("good-read", "good", "read")])
    bad = FakeProvider("bad", [], fail=True)
    reg = ToolRegistry([good, bad])
    await reg.load()
    assert [s.name for s in reg.specs()] == ["good-read"]
    assert "bad" in reg.errors


async def test_aclose_closes_all_providers() -> None:
    a, b = FakeProvider("a", []), FakeProvider("b", [])
    reg = ToolRegistry([a, b])
    await reg.aclose()
    assert a.closed and b.closed


def test_build_registry_filters_disabled_servers() -> None:
    settings = TicoSettings(
        mcp_servers=[
            MCPServerConfig(name="on", command="npx"),
            MCPServerConfig(name="off", command="npx", enabled=False),
        ]
    )
    native = FakeProvider("native", [])
    reg = build_registry(settings, extra_providers=[native])
    provider_names = {p.name for p in reg._providers}
    assert provider_names == {"native", "on"}
