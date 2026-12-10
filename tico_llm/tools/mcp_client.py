"""An MCP server, launched over stdio, exposed as a :class:`ToolProvider`.

Wraps the official ``mcp`` SDK. The SDK is an optional dependency
(``pip install 'tico-llm[tools]'``), imported lazily so this module loads
without it and fails with a clear message only when tools are actually used.

The server process is started on first use and kept alive across calls; its
context managers are held open in an :class:`~contextlib.AsyncExitStack` and
released by :meth:`aclose`.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from contextlib import AsyncExitStack
from typing import Any

from tico_llm.core.config import MCPServerConfig
from tico_llm.tools.base import ToolResult, ToolSpec, namespaced

_INSTALL_HINT = "Tool use needs the MCP SDK: pip install 'tico-llm[tools]'"


def _import_sdk() -> tuple[Any, Any, Any]:
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise RuntimeError(_INSTALL_HINT) from exc
    return ClientSession, StdioServerParameters, stdio_client


def _base_environment() -> dict[str, str]:
    """A minimal, inheritable environment so ``npx``/``uvx`` can be found."""
    try:
        from mcp.client.stdio import get_default_environment

        return dict(get_default_environment())
    except Exception:  # pragma: no cover - fallback for older/newer SDKs
        return dict(os.environ)


def render_content(blocks: Any, structured: Any = None) -> str:
    """Flatten an MCP tool result's content blocks into plain text."""
    if not blocks:
        if structured:
            import json

            return json.dumps(structured, ensure_ascii=False)
        return ""
    parts: list[str] = []
    for block in blocks:
        text = getattr(block, "text", None)
        if text is None and isinstance(block, dict):
            text = block.get("text")
        if text is not None:
            parts.append(str(text))
            continue
        btype = getattr(block, "type", None) or (
            block.get("type") if isinstance(block, dict) else None
        )
        parts.append(f"[{btype or 'content'}]")
    return "\n".join(parts).strip()


class MCPStdioProvider:
    """A single stdio MCP server, presented as a tool provider."""

    def __init__(
        self,
        config: MCPServerConfig,
        connect_timeout: float = 30.0,
        call_timeout: float = 60.0,
    ) -> None:
        self.config = config
        self.connect_timeout = connect_timeout
        self.call_timeout = call_timeout
        self._stack: AsyncExitStack | None = None
        self._session: Any = None
        self._lock = asyncio.Lock()

    @property
    def name(self) -> str:
        return self.config.name

    async def _ensure(self) -> None:
        if self._session is not None:
            return
        async with self._lock:
            if self._session is not None:
                return
            ClientSession, StdioServerParameters, stdio_client = _import_sdk()
            params = StdioServerParameters(
                command=self.config.command,
                args=list(self.config.args),
                env={**_base_environment(), **self.config.env},
                cwd=self.config.cwd,
            )
            stack = AsyncExitStack()
            try:
                read, write = await asyncio.wait_for(
                    stack.enter_async_context(stdio_client(params)),
                    timeout=self.connect_timeout,
                )
                session = await stack.enter_async_context(ClientSession(read, write))
                await asyncio.wait_for(session.initialize(), timeout=self.connect_timeout)
            except BaseException:
                await stack.aclose()
                raise
            self._stack = stack
            self._session = session

    async def list_tools(self) -> list[ToolSpec]:
        await self._ensure()
        resp = await asyncio.wait_for(self._session.list_tools(), timeout=self.call_timeout)
        specs: list[ToolSpec] = []
        for tool in resp.tools:
            specs.append(
                ToolSpec(
                    name=namespaced(self.name, tool.name),
                    provider=self.name,
                    raw_name=tool.name,
                    description=getattr(tool, "description", None) or "",
                    input_schema=getattr(tool, "inputSchema", None) or {},
                )
            )
        return specs

    async def call_tool(self, spec: ToolSpec, arguments: dict[str, Any]) -> ToolResult:
        await self._ensure()
        try:
            result = await asyncio.wait_for(
                self._session.call_tool(spec.raw_name, arguments),
                timeout=self.call_timeout,
            )
        except TimeoutError:
            return ToolResult(
                content=f"Tool {spec.name} timed out after {self.call_timeout:.0f}s.",
                is_error=True,
            )
        content = render_content(
            getattr(result, "content", None),
            getattr(result, "structuredContent", None),
        )
        return ToolResult(content=content, is_error=bool(getattr(result, "isError", False)))

    async def aclose(self) -> None:
        stack, self._stack = self._stack, None
        self._session = None
        if stack is not None:
            # A server that is already gone must not break shutdown.
            with contextlib.suppress(Exception):
                await stack.aclose()
