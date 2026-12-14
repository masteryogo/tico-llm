"""Aggregates tool providers into one namespace the model and loop can use.

The registry is the authoritative ``name -> (provider, spec)`` map. It loads
tools from every provider, resolves name collisions (two tools can collapse to
the same 64-char identifier), isolates a provider that fails to list, and
dispatches calls to the owning provider. Permission is *not* decided here — the
loop applies the policy before asking the registry to run anything.
"""

from __future__ import annotations

import logging
from typing import Any

from tico_llm.core.config import MCPServerConfig, TicoSettings
from tico_llm.tools.base import ToolProvider, ToolResult, ToolSpec, to_openai_tool
from tico_llm.tools.mcp_client import MCPStdioProvider

logger = logging.getLogger(__name__)

_MAX_NAME_LEN = 64


class ToolRegistry:
    """Loads, namespaces, and dispatches tools across all providers."""

    def __init__(self, providers: list[ToolProvider]) -> None:
        self._providers = list(providers)
        self._by_name: dict[str, tuple[ToolProvider, ToolSpec]] = {}
        self._specs: list[ToolSpec] = []
        self.errors: dict[str, str] = {}
        self._loaded = False

    def _unique(self, name: str) -> str:
        """Return ``name`` if free, else a suffixed variant within the length cap."""
        if name not in self._by_name:
            return name
        for i in range(2, 100):
            suffix = f"-{i}"
            candidate = name[: _MAX_NAME_LEN - len(suffix)] + suffix
            if candidate not in self._by_name:
                return candidate
        raise RuntimeError(f"Cannot find a unique name for {name!r}")

    async def load(self) -> None:
        """Query every provider once and build the tool map (cached)."""
        if self._loaded:
            return
        self._by_name.clear()
        self._specs.clear()
        self.errors.clear()
        for provider in self._providers:
            try:
                specs = await provider.list_tools()
            except Exception as exc:
                self.errors[provider.name] = str(exc)
                logger.warning("MCP provider %s failed to list tools: %s", provider.name, exc)
                continue
            for spec in specs:
                unique = self._unique(spec.name)
                if unique != spec.name:
                    spec = spec.model_copy(update={"name": unique})
                self._by_name[unique] = (provider, spec)
                self._specs.append(spec)
        self._loaded = True

    async def refresh(self) -> None:
        self._loaded = False
        await self.load()

    def specs(self) -> list[ToolSpec]:
        return list(self._specs)

    def openai_tools(self) -> list[dict[str, Any]]:
        return [to_openai_tool(s) for s in self._specs]

    def resolve(self, name: str) -> tuple[ToolProvider, ToolSpec] | None:
        return self._by_name.get(name)

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        """Dispatch a call to the owning provider (no permission check here)."""
        found = self.resolve(name)
        if found is None:
            return ToolResult(content=f"Unknown tool: {name}", is_error=True)
        provider, spec = found
        try:
            return await provider.call_tool(spec, arguments)
        except Exception as exc:
            return ToolResult(content=f"Tool {name} failed: {exc}", is_error=True)

    async def aclose(self) -> None:
        for provider in self._providers:
            try:
                await provider.aclose()
            except Exception as exc:  # pragma: no cover - best-effort shutdown
                logger.warning("Error closing provider %s: %s", provider.name, exc)


def build_registry(
    settings: TicoSettings,
    extra_providers: list[ToolProvider] | None = None,
) -> ToolRegistry:
    """Build a registry from configured MCP servers plus any native providers.

    Native providers come first so their tools win a name collision over an
    external server's.
    """
    providers: list[ToolProvider] = list(extra_providers or [])
    for server in settings.mcp_servers:
        if isinstance(server, MCPServerConfig) and server.enabled:
            providers.append(MCPStdioProvider(server))
    return ToolRegistry(providers)
