"""Core tool abstractions shared by native tools, the MCP host, and the loop.

A *tool* is something the model can call: a function with a JSON-Schema input.
A *provider* is a source of tools — a native in-process helper or an external
MCP server. The loop (and the policy engine) treat both the same way, so the
rest of the system never needs to know where a tool came from.
"""

from __future__ import annotations

import re
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

#: OpenAI function names allow only these characters and cap at 64 chars.
#: Anything else in a provider/tool name is replaced before the model sees it.
_INVALID_NAME_CHARS = re.compile(r"[^a-zA-Z0-9_-]")
_MAX_NAME_LEN = 64


class ToolSpec(BaseModel):
    """A single callable tool, in the form the model and loop both need.

    ``name`` is the model-facing, namespaced identifier (``filesystem-read_file``);
    ``raw_name`` is what the provider itself calls the tool, used to dispatch.
    """

    name: str
    provider: str
    raw_name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """The outcome of a tool call.

    ``content`` is untrusted data — it may be a file's bytes, a web page, or a
    command's output, any of which can carry text crafted to steer the model.
    The loop feeds it back as a ``tool`` message but never as an instruction to
    bypass policy.
    """

    content: str
    is_error: bool = False


@runtime_checkable
class ToolProvider(Protocol):
    """A source of tools. Native helpers and MCP servers both implement this."""

    @property
    def name(self) -> str:
        """The provider's namespace, e.g. ``filesystem`` or ``docs``."""
        ...

    async def list_tools(self) -> list[ToolSpec]:
        """Return the tools this provider currently offers."""
        ...

    async def call_tool(self, spec: ToolSpec, arguments: dict[str, Any]) -> ToolResult:
        """Invoke ``spec`` with ``arguments`` and return its result."""
        ...

    async def aclose(self) -> None:
        """Release any resources (subprocesses, connections)."""
        ...


def sanitize_name(raw: str) -> str:
    """Make ``raw`` a legal OpenAI function-name fragment (never empty)."""
    cleaned = _INVALID_NAME_CHARS.sub("_", raw.strip())
    return cleaned or "tool"


def namespaced(provider: str, tool: str) -> str:
    """Build the model-facing name ``provider-tool``.

    Do not parse this back into its parts: both halves may contain ``-`` or
    ``_``, so the split is ambiguous. The registry keeps the authoritative
    name->spec mapping and resolves uniqueness after truncation.
    """
    return f"{sanitize_name(provider)}-{sanitize_name(tool)}"[:_MAX_NAME_LEN]


def to_openai_tool(spec: ToolSpec) -> dict[str, Any]:
    """Render a :class:`ToolSpec` as an OpenAI ``tools`` entry."""
    return {
        "type": "function",
        "function": {
            "name": spec.name,
            "description": spec.description,
            "parameters": spec.input_schema or {"type": "object", "properties": {}},
        },
    }
