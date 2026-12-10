"""Tests for the MCP stdio provider using a fake session (no real subprocess)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from tico_llm.core.config import MCPServerConfig
from tico_llm.tools.mcp_client import MCPStdioProvider, render_content


@dataclass
class FakeTool:
    name: str
    description: str | None = None
    inputSchema: dict[str, Any] | None = None  # noqa: N815 - mirrors SDK field name


@dataclass
class FakeToolsResp:
    tools: list[FakeTool]


@dataclass
class FakeTextBlock:
    text: str
    type: str = "text"


@dataclass
class FakeCallResult:
    content: list[Any]
    isError: bool = False  # noqa: N815 - mirrors SDK field name
    structuredContent: Any = None  # noqa: N815 - mirrors SDK field name


@dataclass
class FakeSession:
    tools: list[FakeTool] = field(default_factory=list)
    delay: float = 0.0
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    async def list_tools(self) -> FakeToolsResp:
        return FakeToolsResp(tools=self.tools)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> FakeCallResult:
        self.calls.append((name, arguments))
        if self.delay:
            await asyncio.sleep(self.delay)
        return FakeCallResult(content=[FakeTextBlock(text=f"ran {name}")])


def _provider(session: FakeSession, **kw: Any) -> MCPStdioProvider:
    p = MCPStdioProvider(MCPServerConfig(name="fs", command="npx"), **kw)
    p._session = session  # bypass the real stdio connect
    return p


def test_render_content_variants() -> None:
    assert render_content([FakeTextBlock(text="hello")]) == "hello"
    assert render_content([{"type": "text", "text": "hi"}]) == "hi"
    assert render_content([{"type": "image"}]) == "[image]"
    assert render_content([], structured={"a": 1}) == '{"a": 1}'
    assert render_content(None) == ""


async def test_list_tools_namespaces_specs() -> None:
    session = FakeSession(
        tools=[FakeTool(name="read_file", description="Read", inputSchema={"type": "object"})]
    )
    specs = await _provider(session).list_tools()
    assert len(specs) == 1
    assert specs[0].name == "fs-read_file"
    assert specs[0].provider == "fs"
    assert specs[0].raw_name == "read_file"
    assert specs[0].description == "Read"


async def test_call_tool_returns_result() -> None:
    session = FakeSession()
    provider = _provider(session)
    spec = (await _provider(FakeSession(tools=[FakeTool("read_file")])).list_tools())[0]
    res = await provider.call_tool(spec, {"path": "x"})
    assert res.content == "ran read_file"
    assert res.is_error is False
    assert session.calls == [("read_file", {"path": "x"})]


async def test_call_tool_times_out() -> None:
    session = FakeSession(delay=1.0)
    provider = _provider(session, call_timeout=0.02)
    from tico_llm.tools.base import ToolSpec

    spec = ToolSpec(name="fs-read_file", provider="fs", raw_name="read_file")
    res = await provider.call_tool(spec, {})
    assert res.is_error is True
    assert "timed out" in res.content


async def test_aclose_without_connection_is_safe() -> None:
    provider = MCPStdioProvider(MCPServerConfig(name="fs", command="npx"))
    await provider.aclose()  # no stack yet, must not raise
