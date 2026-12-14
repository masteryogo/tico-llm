"""The read-only Git tools: what they answer, and what they refuse.

The refusals carry most of the weight here. These tools hand a model the
output of a subprocess, so the tests that matter are the ones proving a path
outside the allowed roots never reaches git, and that nothing the model writes
can become a git argument.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest

from tico_llm.tools.base import ToolSpec
from tico_llm.tools.git import MAX_LOG_COUNT, build_git_tools
from tico_llm.tools.policy import classify

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _repo(path: Path, *, name: str = "João Pedro") -> Path:
    """A real repository with one commit, authored under a non-ASCII name."""
    path.mkdir(parents=True, exist_ok=True)
    run = lambda *a: subprocess.run(  # noqa: E731
        ["git", *a], cwd=path, check=True, capture_output=True
    )
    run("init", "-q", "-b", "main")
    run("config", "user.email", "dev@example.invalid")
    run("config", "user.name", name)
    (path / "README.md").write_text("primeira linha\n", encoding="utf-8")
    run("add", "README.md")
    run("commit", "-qm", "commit inicial")
    return path


def _tools(roots: list[Path]) -> dict[str, object]:
    return {t.name: t for t in build_git_tools(roots)}


def _call(tool: object, args: dict[str, object]) -> object:
    return asyncio.run(tool.handler(args))  # type: ignore[attr-defined]


# --- Registration ---------------------------------------------------------


def test_no_roots_means_no_git_tools() -> None:
    """Git needs a work tree; with no allowed folder there is nothing to read."""
    assert build_git_tools([]) == []


def test_the_policy_already_grants_these_as_read() -> None:
    """status/log/diff are read tokens, so no security rule needs relaxing."""
    for tool in build_git_tools([Path.cwd()]):
        spec = ToolSpec(
            name=f"tico__{tool.name}",
            provider="tico",
            raw_name=tool.name,
            description="",
            input_schema={},
        )
        assert classify(spec) == "read"


# --- What they answer -----------------------------------------------------


def test_status_reports_branch_and_a_dirty_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "proj")
    (repo / "README.md").write_text("mudou\n", encoding="utf-8")
    result = _call(_tools([repo])["git_status"], {})
    assert "## main" in result.content  # type: ignore[attr-defined]
    assert "README.md" in result.content  # type: ignore[attr-defined]


def test_log_preserves_a_non_ascii_author(tmp_path: Path) -> None:
    """Accented names are the norm, not an edge case: they must survive git."""
    repo = _repo(tmp_path / "proj")
    result = _call(_tools([repo])["git_log"], {})
    assert "João Pedro" in result.content  # type: ignore[attr-defined]
    assert "\ufffd" not in result.content  # type: ignore[attr-defined]


def test_log_count_is_clamped_not_rejected(tmp_path: Path) -> None:
    """A model asking for 10 000 commits wants 'the history', not an error."""
    repo = _repo(tmp_path / "proj")
    result = _call(_tools([repo])["git_log"], {"max_count": MAX_LOG_COUNT * 100})
    assert result.is_error is False  # type: ignore[attr-defined]
    result = _call(_tools([repo])["git_log"], {"max_count": "nonsense"})
    assert result.is_error is False  # type: ignore[attr-defined]


def test_diff_shows_an_uncommitted_change(tmp_path: Path) -> None:
    repo = _repo(tmp_path / "proj")
    (repo / "README.md").write_text("segunda linha\n", encoding="utf-8")
    result = _call(_tools([repo])["git_diff"], {})
    assert "segunda linha" in result.content  # type: ignore[attr-defined]


def test_repo_is_optional_only_when_there_is_one_root(tmp_path: Path) -> None:
    """With a choice to make, the model must make it rather than guess."""
    a = _repo(tmp_path / "a")
    b = _repo(tmp_path / "b")
    assert _call(_tools([a])["git_status"], {}).is_error is False  # type: ignore[attr-defined]
    ambiguous = _call(_tools([a, b])["git_status"], {})
    assert ambiguous.is_error is True  # type: ignore[attr-defined]
    assert "needs a 'repo'" in ambiguous.content  # type: ignore[attr-defined]


# --- What they refuse -----------------------------------------------------


def test_a_repo_outside_the_roots_is_refused(tmp_path: Path) -> None:
    allowed = _repo(tmp_path / "allowed")
    outside = _repo(tmp_path / "outside")
    result = _call(_tools([allowed])["git_status"], {"repo": str(outside)})
    assert result.is_error is True  # type: ignore[attr-defined]
    assert "outside the allowed roots" in result.content  # type: ignore[attr-defined]


def test_a_path_in_another_allowed_repo_is_refused(tmp_path: Path) -> None:
    """Being allowed is not enough: a pathspec must belong to its own repo."""
    a = _repo(tmp_path / "a")
    b = _repo(tmp_path / "b")
    result = _call(_tools([a, b])["git_diff"], {"repo": str(a), "path": str(b / "README.md")})
    assert result.is_error is True  # type: ignore[attr-defined]
    assert "outside the repository" in result.content  # type: ignore[attr-defined]


def test_a_path_that_looks_like_a_flag_is_treated_as_a_path(tmp_path: Path) -> None:
    """`--` is what stops a crafted value from becoming a git option."""
    repo = _repo(tmp_path / "proj")
    result = _call(_tools([repo])["git_log"], {"path": "--output=/tmp/pwned"})
    # Resolved as a (missing) file inside the repo, never parsed as an option.
    assert "outside the repository" not in result.content  # type: ignore[attr-defined]
    assert not Path("/tmp/pwned").exists()


def test_a_directory_that_is_not_a_repository_errors_clearly(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    result = _call(_tools([plain])["git_status"], {})
    assert result.is_error is True  # type: ignore[attr-defined]
