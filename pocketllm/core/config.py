"""Configuration management for PocketLLM (env vars + ~/.pocketllm/config.json)."""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

RoutingMode = Literal["auto", "local", "cloud_free"]


def default_data_dir() -> Path:
    env_dir = os.environ.get("POCKETLLM_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".pocketllm").resolve()


class PersistedConfig(BaseModel):
    """User-editable settings stored in ~/.pocketllm/config.json."""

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


class PocketLLMSettings(BaseSettings):
    """Runtime settings merging defaults, ~/.pocketllm/config.json, and env vars."""

    model_config = SettingsConfigDict(
        env_prefix="POCKETLLM_",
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
        return self.data_dir / "pocketllm.db"

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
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
) -> PocketLLMSettings:
    """Load settings combining config.json and standard provider env vars."""
    base_dir = data_dir or default_data_dir()
    cfg_path = base_dir / "config.json"
    file_data: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            file_data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            file_data = {}

    settings = PocketLLMSettings(data_dir=base_dir, **file_data)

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
    settings: PocketLLMSettings,
    updates: dict[str, Any],
) -> PocketLLMSettings:
    """Persist safe user settings to config.json and return refreshed settings."""
    settings.ensure_dirs()
    existing: dict[str, Any] = {}
    if settings.config_path.exists():
        try:
            existing = json.loads(settings.config_path.read_text(encoding="utf-8"))
        except Exception:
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
    return load_settings(data_dir=settings.data_dir)
