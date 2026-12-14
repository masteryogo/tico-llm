"""Tests for the tool-use configuration schema (MCP servers + policy)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from tico_llm.core.config import (
    MCPServerConfig,
    PersistedConfig,
    TicoSettings,
    join_fs_roots,
    load_settings,
    parse_fs_roots,
    save_persisted_config,
)


def test_mcp_server_config_defaults() -> None:
    server = MCPServerConfig(name="filesystem", command="npx")
    assert server.args == []
    assert server.env == {}
    assert server.cwd is None
    assert server.enabled is True


def test_tools_default_off_and_empty() -> None:
    cfg = PersistedConfig()
    assert cfg.tools_enabled is False
    assert cfg.mcp_servers == []
    assert cfg.tool_overrides == {}
    assert cfg.tool_fs_roots is None
    assert cfg.tool_max_iterations == 6


def test_settings_coerce_mcp_servers_from_dicts(tmp_path: Path) -> None:
    cfg = TicoSettings(
        data_dir=tmp_path / "data",
        mcp_servers=[
            {
                "name": "filesystem",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
            }
        ],
    )
    assert len(cfg.mcp_servers) == 1
    assert isinstance(cfg.mcp_servers[0], MCPServerConfig)
    assert cfg.mcp_servers[0].name == "filesystem"


def test_save_persisted_config_round_trips_tools(tmp_path: Path) -> None:
    cfg = TicoSettings(data_dir=tmp_path / "data")
    updated = save_persisted_config(
        cfg,
        {
            "tools_enabled": True,
            "mcp_servers": [
                {"name": "git", "command": "uvx", "args": ["mcp-server-git"]}
            ],
            "tool_overrides": {"git.commit": "ask", "filesystem.read_file": "allow"},
            "tool_fs_roots": str(tmp_path),
            "tool_max_iterations": 10,
        },
    )

    assert updated.tools_enabled is True
    assert updated.mcp_servers[0].name == "git"
    assert updated.tool_overrides["git.commit"] == "ask"
    assert updated.tool_max_iterations == 10

    # Persisted to disk and reloadable.
    on_disk = json.loads((cfg.data_dir / "config.json").read_text(encoding="utf-8"))
    assert on_disk["tools_enabled"] is True
    assert on_disk["mcp_servers"][0]["command"] == "uvx"

    reloaded = load_settings(data_dir=cfg.data_dir)
    assert reloaded.mcp_servers[0].name == "git"


def test_public_dict_masks_server_env(tmp_path: Path) -> None:
    cfg = TicoSettings(
        data_dir=tmp_path / "data",
        tools_enabled=True,
        mcp_servers=[
            MCPServerConfig(
                name="fetch",
                command="uvx",
                args=["mcp-server-fetch"],
                env={"SECRET_TOKEN": "s3cr3t"},
            )
        ],
    )
    public = cfg.to_public_dict()

    assert public["tools_enabled"] is True
    server_view = public["mcp_servers"][0]
    assert server_view["name"] == "fetch"
    assert server_view["env_keys"] == ["SECRET_TOKEN"]
    # The secret value must not appear anywhere in the public view.
    assert "s3cr3t" not in json.dumps(public)


def test_public_config_exposes_roots_already_split(tmp_path: Path) -> None:
    """A UI cannot split the stored string itself: the separator is per-platform."""
    settings = TicoSettings(
        data_dir=tmp_path,
        tool_fs_roots=os.pathsep.join([str(tmp_path / "a"), str(tmp_path / "b")]),
    )
    public = settings.to_public_dict()
    assert len(public["tool_fs_roots_list"]) == 2
    assert public["tool_fs_roots_list"][0].endswith("a")


def test_joining_roots_is_the_inverse_of_parsing(tmp_path: Path) -> None:
    raw = join_fs_roots([str(tmp_path / "a"), "  ", str(tmp_path / "b")])
    assert raw is not None
    # Blank entries are dropped rather than producing an empty root, which
    # would resolve to the current directory and widen the sandbox silently.
    assert len(parse_fs_roots(raw)) == 2


def test_no_roots_joins_to_none() -> None:
    """None, not an empty string: an empty value must mean 'no disk access'."""
    assert join_fs_roots([]) is None
    assert join_fs_roots(["", "   "]) is None
