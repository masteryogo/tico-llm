"""The permission engine: decides whether a tool call may run.

The rule, agreed with the operator:

* **read** tools run freely (``allow``);
* **write** and **exec** tools need confirmation (``ask``);
* ``ask`` becomes an interactive prompt where a human is present, and degrades
  to ``deny`` for a headless caller unless the operator pre-authorised the tool
  in ``tool_overrides``;
* when ``tool_fs_roots`` is set, any path argument outside those roots is denied
  outright, reads included.

Every decision is pure: it reads the tool's name, its arguments and the config,
never the model's intent. A prompt-injected model cannot talk its way past it.
"""

from __future__ import annotations

import os
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from tico_llm.core.config import ToolPermission
from tico_llm.tools.base import ToolSpec

AccessClass = Literal["read", "write", "exec"]

#: Argument keys that carry a filesystem path we must confine.
_PATH_KEYS = frozenset(
    {"path", "paths", "file", "files", "filepath", "file_path", "directory", "dir", "cwd"}
)

#: Keyword tokens that classify a tool by its (provider's own) name. Checked
#: exec -> write -> read; anything unmatched is treated as ``exec`` (most
#: restrictive) so an unfamiliar tool always needs confirmation.
_EXEC_TOKENS = frozenset(
    {"exec", "execute", "run", "shell", "command", "cmd", "spawn", "kill",
     "process", "eval", "bash", "powershell", "terminal"}
)
_WRITE_TOKENS = frozenset(
    {"write", "create", "edit", "update", "delete", "remove", "move", "rename",
     "put", "append", "insert", "set", "mkdir", "copy", "save", "patch",
     "commit", "push", "upload", "unlink", "truncate", "chmod"}
)
_READ_TOKENS = frozenset(
    {"read", "get", "list", "search", "find", "stat", "info", "show", "cat",
     "view", "query", "fetch", "head", "grep", "describe", "inspect", "ls",
     "tree", "log", "diff", "status", "blame"}
)

_DEFAULT_BY_ACCESS: dict[AccessClass, ToolPermission] = {
    "read": "allow",
    "write": "ask",
    "exec": "ask",
}


class PolicyDecision(BaseModel):
    """The resolved verdict for one tool call."""

    permission: ToolPermission
    access: AccessClass
    reason: str


def parse_fs_roots(raw: str | None) -> list[Path]:
    """Parse an ``os.pathsep``-separated roots string into resolved paths."""
    roots: list[Path] = []
    for part in (raw or "").split(os.pathsep):
        part = part.strip()
        if not part:
            continue
        try:
            roots.append(Path(part).expanduser().resolve())
        except OSError:
            continue
    return roots


def _tokens(name: str) -> set[str]:
    return {t for t in name.lower().replace("-", "_").split("_") if t}


def classify(spec: ToolSpec) -> AccessClass:
    """Classify a tool as read/write/exec from its name (most restrictive wins)."""
    tokens = _tokens(spec.raw_name) | _tokens(spec.name)
    if tokens & _EXEC_TOKENS:
        return "exec"
    if tokens & _WRITE_TOKENS:
        return "write"
    if tokens & _READ_TOKENS:
        return "read"
    return "exec"


class ToolPolicy:
    """Resolves a :class:`PolicyDecision` for each tool call."""

    def __init__(
        self,
        overrides: dict[str, ToolPermission] | None = None,
        fs_roots: list[Path] | None = None,
    ) -> None:
        self.overrides = dict(overrides or {})
        self.fs_roots = list(fs_roots or [])

    @classmethod
    def from_settings(cls, settings: Any) -> ToolPolicy:
        return cls(
            overrides=dict(getattr(settings, "tool_overrides", {}) or {}),
            fs_roots=parse_fs_roots(getattr(settings, "tool_fs_roots", None)),
        )

    def _override_for(self, name: str) -> ToolPermission | None:
        """Exact name wins over the first matching glob pattern."""
        if name in self.overrides:
            return self.overrides[name]
        for pattern, perm in self.overrides.items():
            if fnmatchcase(name, pattern):
                return perm
        return None

    def base_permission(self, spec: ToolSpec) -> tuple[AccessClass, ToolPermission, bool]:
        """The permission a tool has before any call's arguments are looked at.

        Returns ``(access, permission, overridden)``. Used to show the user what
        a tool will do; ``decide`` remains the only thing that runs it.
        """
        access = classify(spec)
        override = self._override_for(spec.name)
        if override is not None:
            return access, override, True
        return access, _DEFAULT_BY_ACCESS[access], False

    def _iter_path_args(self, arguments: dict[str, Any]) -> list[str]:
        paths: list[str] = []
        for key, value in arguments.items():
            if key.lower() not in _PATH_KEYS:
                continue
            if isinstance(value, str):
                paths.append(value)
            elif isinstance(value, list):
                paths.extend(v for v in value if isinstance(v, str))
        return paths

    def _path_escapes_roots(self, arguments: dict[str, Any]) -> str | None:
        """Return the first path outside the configured roots, or ``None``."""
        if not self.fs_roots:
            return None
        for raw in self._iter_path_args(arguments):
            try:
                resolved = Path(raw).expanduser().resolve()
            except OSError:
                return raw
            if not any(
                resolved == root or resolved.is_relative_to(root) for root in self.fs_roots
            ):
                return raw
        return None

    def decide(
        self,
        spec: ToolSpec,
        arguments: dict[str, Any],
        *,
        interactive: bool,
    ) -> PolicyDecision:
        """Resolve the final permission for a concrete call."""
        access = classify(spec)

        # Path confinement overrides everything else when roots are configured.
        escaped = self._path_escapes_roots(arguments)
        if escaped is not None:
            return PolicyDecision(
                permission="deny",
                access=access,
                reason=f"path {escaped!r} is outside the allowed roots",
            )

        override = self._override_for(spec.name)
        base: ToolPermission = override if override is not None else _DEFAULT_BY_ACCESS[access]
        source = "override" if override is not None else f"{access} default"

        if base == "deny":
            return PolicyDecision(
                permission="deny", access=access, reason=f"denied by {source}"
            )
        if base == "allow":
            return PolicyDecision(
                permission="allow", access=access, reason=f"allowed by {source}"
            )

        # base == "ask"
        if interactive:
            return PolicyDecision(
                permission="ask", access=access, reason=f"confirmation required ({source})"
            )
        return PolicyDecision(
            permission="deny",
            access=access,
            reason=(
                f"{source} needs confirmation but no human is reachable; "
                "pre-authorise this tool in tool_overrides to allow it"
            ),
        )


class AuditLogger:
    """Appends one JSON line per tool decision to ``data_dir/tool_audit.log``."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def record(
        self,
        spec: ToolSpec,
        decision: PolicyDecision,
        *,
        executed: bool,
        arguments: dict[str, Any] | None = None,
    ) -> None:
        import datetime as _dt
        import json as _json

        entry = {
            "ts": _dt.datetime.now(_dt.UTC).isoformat(),
            "tool": spec.name,
            "provider": spec.provider,
            "access": decision.access,
            "permission": decision.permission,
            "executed": executed,
            "reason": decision.reason,
            "arg_keys": sorted((arguments or {}).keys()),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(_json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            # Auditing must never break a tool call; a lost line is tolerable.
            pass
