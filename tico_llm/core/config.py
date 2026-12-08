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


def _restrict_file(path: Path) -> None:
    """Make a file owner-read/write only on POSIX; a no-op on Windows."""
    if os.name == "nt":
        return
    with contextlib.suppress(OSError):
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)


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
    settings.config_path.write_text(
        json.dumps(validated.model_dump(), indent=2),
        encoding="utf-8",
    )
    _restrict_file(settings.config_path)
    return load_settings(data_dir=settings.data_dir)
