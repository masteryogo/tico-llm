"""Tests for the tool abstraction layer (specs, naming, OpenAI rendering)."""

from __future__ import annotations

from typing import Any

from tico_llm.tools.base import (
    ToolProvider,
    ToolResult,
    ToolSpec,
    namespaced,
    sanitize_name,
    to_openai_tool,
)


def test_sanitize_name_replaces_illegal_chars() -> None:
    assert sanitize_name("filesystem.read_file") == "filesystem_read_file"
    assert sanitize_name("web fetch!") == "web_fetch_"
    assert sanitize_name("   ") == "tool"


def test_namespaced_format_and_length_cap() -> None:
    assert namespaced("filesystem", "read_file") == "filesystem-read_file"
    assert namespaced("git.tools", "log") == "git_tools-log"
    long = namespaced("x" * 50, "y" * 50)
    assert len(long) == 64


def test_tool_result_defaults() -> None:
    res = ToolResult(content="ok")
    assert res.content == "ok"
    assert res.is_error is False


def test_to_openai_tool_shape() -> None:
    spec = ToolSpec(
        name="filesystem-read_file",
        provider="filesystem",
        raw_name="read_file",
        description="Read a file",
        input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
    )
    rendered = to_openai_tool(spec)
    assert rendered["type"] == "function"
    assert rendered["function"]["name"] == "filesystem-read_file"
    assert rendered["function"]["parameters"]["properties"]["path"]["type"] == "string"


def test_to_openai_tool_defaults_empty_schema() -> None:
    spec = ToolSpec(name="t-noop", provider="t", raw_name="noop")
    rendered = to_openai_tool(spec)
    assert rendered["function"]["parameters"] == {"type": "object", "properties": {}}


def test_protocol_is_runtime_checkable() -> None:
    class Dummy:
        name = "dummy"

        async def list_tools(self) -> list[ToolSpec]:
            return []

        async def call_tool(
            self, spec: ToolSpec, arguments: dict[str, Any]
        ) -> ToolResult:
            return ToolResult(content="")

        async def aclose(self) -> None:
            return None

    assert isinstance(Dummy(), ToolProvider)
    assert not isinstance(object(), ToolProvider)
