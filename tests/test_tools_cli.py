"""Tests for the `tico tools` CLI group."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from tico_llm.cli.main import app as cli_app
from tico_llm.core.storage import PocketStorage

runner = CliRunner()


def test_tools_list_json(tmp_path: Path) -> None:
    result = runner.invoke(
        cli_app, ["tools", "list", "--json"], env={"TICO_DATA_DIR": str(tmp_path)}
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    names = {t["name"] for t in data["tools"]}
    # The native provider is always present.
    assert {"tico-rag_search", "tico-search_docs"} <= names


def test_tools_index_docs(tmp_path: Path) -> None:
    db = tmp_path / "db.json"
    db.write_text(
        json.dumps(
            {
                "stdtypes#list.sort": "<p>Sort the list in place.</p>",
                "stdtypes#dict.get": "<p>Return the value for a key.</p>",
            }
        ),
        encoding="utf-8",
    )
    result = runner.invoke(
        cli_app,
        ["tools", "index-docs", str(db), "--slug", "python"],
        env={"TICO_DATA_DIR": str(tmp_path)},
    )
    assert result.exit_code == 0, result.output
    assert "2" in result.output

    # The entries landed in the shared store under the devdocs: source prefix.
    storage = PocketStorage(tmp_path / "tico.db")
    sources = [d.source for d in storage.list_documents()]
    assert all(s.startswith("devdocs:python:") for s in sources)
    assert len(sources) == 2


def test_tools_index_docs_missing_file(tmp_path: Path) -> None:
    result = runner.invoke(
        cli_app,
        ["tools", "index-docs", str(tmp_path / "nope.json"), "--slug", "x"],
        env={"TICO_DATA_DIR": str(tmp_path)},
    )
    assert result.exit_code != 0
