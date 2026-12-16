"""Configuration management for Tico (env vars + ~/.tico/config.json)."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import stat
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tico_llm.core.reasoning import ReasoningEffort

logger = logging.getLogger(__name__)

RoutingMode = Literal["auto", "local", "cloud_free"]


def default_data_dir() -> Path:
    env_dir = os.environ.get("TICO_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".tico").resolve()


def _restrict_dir(path: Path) -> None:
    """Make a directory owner-only on POSIX; a no-op on Windows (ACL-based)."""
    if os.name == "nt":
        return
    with contextlib.suppress(OSError):
        path.chmod(stat.S_IRWXU)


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


def join_fs_roots(roots: list[str]) -> str | None:
    """Join roots into the stored form, or ``None`` when there are none.

    The inverse of :func:`parse_fs_roots`, and the reason a client may send a
    list: `os.pathsep` is platform-specific, so joining is the daemon's job,
    not the caller's.
    """
    cleaned = [r.strip() for r in roots if r and r.strip()]
    return os.pathsep.join(cleaned) if cleaned else None


def _restrict_file(path: Path) -> None:
    """Make a file owner-read/write only on POSIX; a no-op on Windows."""
    if os.name == "nt":
        return
    with contextlib.suppress(OSError):
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)


#: A tool permission decision. ``ask`` means "confirm with a human"; where no
#: human is reachable (a headless API caller) the policy engine degrades it to
#: ``deny`` unless the operator pre-authorised the tool via ``tool_overrides``.
ToolPermission = Literal["allow", "ask", "deny"]


class MCPServerConfig(BaseModel):
    """An MCP server Tico launches over stdio to borrow its tools.

    ``env`` may carry secrets (an API key a server needs), so it is never
    echoed by :meth:`TicoSettings.to_public_dict`.
    """

    name: str
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None
    enabled: bool = True


class PersistedConfig(BaseModel):
    """User-editable settings stored in ~/.tico/config.json."""

    routing_mode: RoutingMode = "auto"
    default_local_model: str | None = None
    prefer_coding: bool = False
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_model: str = "gemini-2.5-flash"
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    enable_embeddings: bool = False

    # --- Tool use (MCP host) ---
    #: Master switch. With tools off, Tico stays a pure router.
    tools_enabled: bool = False
    #: MCP servers Tico launches to expose their tools to the model.
    mcp_servers: list[MCPServerConfig] = Field(default_factory=list)
    #: Per-tool or per-pattern decisions that override the engine's default
    #: read/write/exec classification. This is where pre-authorisation lives:
    #: set a write/exec tool to ``allow`` so headless callers may run it.
    tool_overrides: dict[str, ToolPermission] = Field(default_factory=dict)
    #: ``os.pathsep``-separated directories file tools are confined to.
    tool_fs_roots: str | None = None
    #: Maximum model<->tool round-trips before the loop stops.
    tool_max_iterations: int = 6

    # --- Reasoning & Context Harness ---
    #: Controls thinking budget and hybrid-thinking flags ('none'|'low'|'medium'|'high').
    reasoning_effort: ReasoningEffort = "medium"
    #: Automatically compact old tool outputs/turns before overflowing local ctx_size.
    auto_compact_context: bool = True


class TicoSettings(BaseSettings):
    """Runtime settings merging defaults, ~/.tico/config.json, and env vars."""

    model_config = SettingsConfigDict(
        env_prefix="TICO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Field(default_factory=default_data_dir)
    host: str = "127.0.0.1"
    port: int = 8000
    llama_host: str = "127.0.0.1"
    llama_port: int = 8081
    embed_port: int = 8082
    llama_bin: str | None = None
    require_auth: bool = False
    rag_roots: str | None = None

    tools_enabled: bool = False
    mcp_servers: list[MCPServerConfig] = Field(default_factory=list)
    tool_overrides: dict[str, ToolPermission] = Field(default_factory=dict)
    tool_fs_roots: str | None = None
    tool_max_iterations: int = 6
    reasoning_effort: ReasoningEffort = "medium"
    auto_compact_context: bool = True

    routing_mode: RoutingMode = "auto"
    default_local_model: str | None = None
    prefer_coding: bool = False
    enable_embeddings: bool = False

    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_model: str = "gemini-2.5-flash"
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def bin_dir(self) -> Path:
        return self.data_dir / "bin"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "tico.db"

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    def ensure_dirs(self) -> None:
        """Create the data directories, owner-only on POSIX.

        ``config.json`` holds provider API keys in clear text, so the default
        ``0755``/``0644`` would let any local account read them.
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        _restrict_dir(self.data_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.bin_dir.mkdir(parents=True, exist_ok=True)

    def to_public_dict(self) -> dict[str, Any]:
        """Return settings safe for UI/API responses (masks secret keys)."""
        return {
            "data_dir": str(self.data_dir),
            "host": self.host,
            "port": self.port,
            "routing_mode": self.routing_mode,
            "default_local_model": self.default_local_model,
            "prefer_coding": self.prefer_coding,
            "enable_embeddings": self.enable_embeddings,
            "groq_configured": bool(self.groq_api_key),
            "gemini_configured": bool(self.gemini_api_key),
            "openrouter_configured": bool(self.openrouter_api_key),
            "groq_model": self.groq_model,
            "gemini_model": self.gemini_model,
            "openrouter_model": self.openrouter_model,
            "tools_enabled": self.tools_enabled,
            "tool_fs_roots": self.tool_fs_roots,
            # The same roots, already split. A UI cannot parse the raw string
            # itself: the separator is `os.pathsep`, which differs per platform
            # and is a character the daemon knows and the front end does not.
            "tool_fs_roots_list": [str(p) for p in parse_fs_roots(self.tool_fs_roots)],
            "tool_max_iterations": self.tool_max_iterations,
            "reasoning_effort": self.reasoning_effort,
            "auto_compact_context": self.auto_compact_context,
            "tool_overrides": dict(self.tool_overrides),
            # Server ``env`` can hold secrets, so only non-sensitive fields are
            # surfaced; ``env`` keys and values never leave the daemon here.
            "mcp_servers": [
                {
                    "name": s.name,
                    "command": s.command,
                    "args": list(s.args),
                    "enabled": s.enabled,
                    "env_keys": sorted(s.env.keys()),
                }
                for s in self.mcp_servers
            ],
        }


def load_settings(
    data_dir: Path | None = None,
    create_dirs: bool = True,
) -> TicoSettings:
    """Load settings combining config.json and standard provider env vars."""
    base_dir = data_dir or default_data_dir()
    cfg_path = base_dir / "config.json"
    file_data: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            file_data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            # Falling back silently would look like the user's settings vanished.
            logger.warning(
                "Ignoring unreadable config at %s (%s); using defaults.", cfg_path, exc
            )
            file_data = {}

    settings = TicoSettings(data_dir=base_dir, **file_data)

    # Also honor standard unprefixed API key env vars if set
    if not settings.groq_api_key:
        settings.groq_api_key = os.environ.get("GROQ_API_KEY") or None
    if not settings.gemini_api_key:
        settings.gemini_api_key = (
            os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None
        )
    if not settings.openrouter_api_key:
        settings.openrouter_api_key = os.environ.get("OPENROUTER_API_KEY") or None

    if create_dirs:
        with contextlib.suppress(PermissionError):
            settings.ensure_dirs()
    return settings


def save_persisted_config(
    settings: TicoSettings,
    updates: dict[str, Any],
) -> TicoSettings:
    """Persist safe user settings to config.json and return refreshed settings."""
    settings.ensure_dirs()
    existing: dict[str, Any] = {}
    if settings.config_path.exists():
        try:
            existing = json.loads(settings.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.warning(
                "Replacing unreadable config at %s (%s).", settings.config_path, exc
            )
            existing = {}

    allowed = set(PersistedConfig.model_fields.keys())
    for key, value in updates.items():
        if key in allowed:
            existing[key] = value

    validated = PersistedConfig(**existing)
    # Keys this build does not know are kept verbatim. Two Tico versions can
    # share one config.json -- an installed daemon beside one run from the
    # source tree -- and dumping only the known fields would let the older
    # build silently erase the newer one's settings on its next write.
    unknown = {key: value for key, value in existing.items() if key not in allowed}
    settings.config_path.write_text(
        json.dumps({**unknown, **validated.model_dump()}, indent=2),
        encoding="utf-8",
    )
    _restrict_file(settings.config_path)
    return load_settings(data_dir=settings.data_dir)
