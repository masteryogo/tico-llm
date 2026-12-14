"""Read-only Git tools, confined to the operator's allowed roots.

Three questions cover most of what a model needs from a repository -- what
changed, what happened lately, and what a change looks like -- and none of
them require write access. Nothing here commits, pushes, checks out or
fetches: the tools are named so that :func:`tico_llm.tools.policy.classify`
reads them as ``read`` (``status``, ``log`` and ``diff`` are all read tokens),
and adding a write command would silently land in a stricter class rather
than quietly inherit this one.

Two rules keep this safe to hand to a model:

* **No string from the model ever becomes a git argument.** Subcommands and
  flags are fixed in code; the only values that travel are a repository path
  and an optional file path, both resolved inside the allowed roots, and both
  passed after ``--`` so git can never read them as options.
* **Git never waits for a human.** Credential prompts and the pager would
  hang a subprocess nobody is watching, so both are disabled by environment.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from tico_llm.tools.base import ToolResult
from tico_llm.tools.native import NativeTool, resolve_within

#: Hard cap on a tool's output, matching the file tools: a 10k-line diff
#: would bury the conversation it is meant to inform.
MAX_GIT_CHARS = 20_000

#: A read-only git command on a local repository is fast; anything slower is
#: a repository problem (a lock, a network remote) the model cannot fix.
GIT_TIMEOUT = 20.0

#: Commits shown by ``git_log`` when the caller names no number.
DEFAULT_LOG_COUNT = 20
MAX_LOG_COUNT = 100


def _git_env() -> dict[str, str]:
    """Environment that guarantees git exits instead of waiting for a human."""
    env = dict(os.environ)
    env.update(
        {
            # A repository with an authenticated remote would otherwise block
            # on a credential prompt no one can answer.
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "",
            "GCM_INTERACTIVE": "never",
            # Keeps `status` from taking a write lock on someone's working copy.
            "GIT_OPTIONAL_LOCKS": "0",
            # Git's own messages in one language whatever the operator's locale,
            # so the model reads the same words everywhere. Commit text is not
            # affected: `i18n.logOutputEncoding` below pins that to UTF-8.
            "LC_ALL": "C",
        }
    )
    return env


async def _run_git(repo: Path, args: list[str]) -> ToolResult:
    """Run one fixed git command inside ``repo``.

    ``args`` is built by this module, never by a caller: see the module
    docstring. The repository path is passed with ``-C`` rather than by
    changing this process's directory, which would race every other task.
    """
    argv = [
        "git",
        "--no-pager",
        # Git re-encodes commit text to the locale's charset, which mangles any
        # name or message that is not ASCII -- and the output is decoded as
        # UTF-8 below. Asking for UTF-8 explicitly keeps the two in agreement
        # whatever locale the operator happens to run.
        "-c",
        "i18n.logOutputEncoding=UTF-8",
        # Without this, git escapes non-ASCII filenames as octal bytes.
        "-c",
        "core.quotepath=false",
        "-C",
        str(repo),
        *args,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=_git_env(),
        )
    except FileNotFoundError:
        return ToolResult(
            content="git is not installed or not on PATH.",
            is_error=True,
        )
    except OSError as exc:
        return ToolResult(content=f"Could not run git: {exc}", is_error=True)

    try:
        raw_out, raw_err = await asyncio.wait_for(proc.communicate(), timeout=GIT_TIMEOUT)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return ToolResult(
            content=f"git took longer than {GIT_TIMEOUT:.0f}s and was stopped.",
            is_error=True,
        )

    out = raw_out.decode("utf-8", errors="replace")
    err = raw_err.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        return ToolResult(content=err or f"git exited with {proc.returncode}.", is_error=True)
    if not out.strip():
        return ToolResult(content="(no output)")
    if len(out) > MAX_GIT_CHARS:
        out = out[:MAX_GIT_CHARS] + f"\n\n[... truncated at {MAX_GIT_CHARS} chars]"
    return ToolResult(content=out)


def _resolve_repo(args: dict[str, Any], roots: list[Path], tool: str) -> tuple[Path | None, str]:
    """Resolve the 'repo' argument inside ``roots``, or explain the refusal.

    With exactly one root configured the argument is optional: naming the only
    folder available adds nothing, and a model that has to guess a path tends
    to invent one.
    """
    raw = str(args.get("repo", "")).strip()
    if not raw:
        if len(roots) == 1:
            return roots[0], ""
        names = ", ".join(str(r) for r in roots)
        return None, f"{tool} needs a 'repo'. Allowed roots: {names}"
    resolved, err = resolve_within(raw, roots)
    if err is not None or resolved is None:
        return None, err or "unresolved path"
    if not resolved.is_dir():
        return None, f"Not a directory: {raw}"
    return resolved, ""


def _resolve_pathspec(args: dict[str, Any], repo: Path) -> tuple[str | None, str]:
    """Resolve the optional 'path' argument, confined to ``repo`` itself.

    Returned relative to the repository, because an absolute path outside the
    work tree is not a pathspec git can use -- and confining to the repo (not
    merely to a root) keeps one allowed project from diffing another.
    """
    raw = str(args.get("path", "")).strip()
    if not raw:
        return None, ""
    try:
        candidate = Path(raw)
        resolved = (repo / candidate if not candidate.is_absolute() else candidate).resolve()
    except OSError as exc:
        return None, f"invalid path {raw!r}: {exc}"
    repo_resolved = repo.resolve()
    if resolved != repo_resolved and not resolved.is_relative_to(repo_resolved):
        return None, f"path {raw!r} is outside the repository"
    return resolved.relative_to(repo_resolved).as_posix() or ".", ""


def _git_status_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        repo, err = _resolve_repo(args, roots, "git_status")
        if repo is None:
            return ToolResult(content=err, is_error=True)
        return await _run_git(repo, ["status", "--porcelain=v1", "--branch"])

    return NativeTool(
        name="git_status",
        description=(
            "Show which files in a Git repository are modified, staged or "
            "untracked, and which branch is checked out. Read-only. Use this "
            "before answering anything about the current state of a project."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": (
                        "Absolute path of the repository, inside an allowed "
                        "folder. Optional when only one folder is allowed."
                    ),
                },
            },
        },
        handler=handler,
    )


def _git_log_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        repo, err = _resolve_repo(args, roots, "git_log")
        if repo is None:
            return ToolResult(content=err, is_error=True)
        raw_count = args.get("max_count", DEFAULT_LOG_COUNT)
        try:
            count = int(raw_count)
        except (TypeError, ValueError):
            count = DEFAULT_LOG_COUNT
        # Clamped rather than rejected: a model asking for 10 000 commits wants
        # "the history", and the cap answers that better than an error does.
        count = max(1, min(count, MAX_LOG_COUNT))

        pathspec, err = _resolve_pathspec(args, repo)
        if err:
            return ToolResult(content=err, is_error=True)

        argv = ["log", f"-n{count}", "--date=short", "--format=%h %ad %an: %s"]
        if pathspec is not None:
            # After `--` git reads this as a path, never as an option, however
            # it is spelled.
            argv += ["--", pathspec]
        return await _run_git(repo, argv)

    return NativeTool(
        name="git_log",
        description=(
            "List recent commits of a Git repository, newest first, as "
            "'hash date author: subject'. Read-only. Pass 'path' to see only "
            "the commits that touched one file or folder."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": (
                        "Absolute path of the repository, inside an allowed "
                        "folder. Optional when only one folder is allowed."
                    ),
                },
                "max_count": {
                    "type": "integer",
                    "description": f"How many commits to show (1-{MAX_LOG_COUNT}).",
                },
                "path": {
                    "type": "string",
                    "description": "Optional file or folder inside the repository.",
                },
            },
        },
        handler=handler,
    )


def _git_diff_tool(roots: list[Path]) -> NativeTool:
    async def handler(args: dict[str, Any]) -> ToolResult:
        repo, err = _resolve_repo(args, roots, "git_diff")
        if repo is None:
            return ToolResult(content=err, is_error=True)
        pathspec, err = _resolve_pathspec(args, repo)
        if err:
            return ToolResult(content=err, is_error=True)

        argv = ["diff"]
        if bool(args.get("staged", False)):
            argv.append("--staged")
        if pathspec is not None:
            argv += ["--", pathspec]
        return await _run_git(repo, argv)

    return NativeTool(
        name="git_diff",
        description=(
            "Show the uncommitted changes in a Git repository as a unified "
            "diff. Read-only. Pass staged=true for what is already staged, and "
            "'path' to limit the diff to one file or folder."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": (
                        "Absolute path of the repository, inside an allowed "
                        "folder. Optional when only one folder is allowed."
                    ),
                },
                "staged": {
                    "type": "boolean",
                    "description": "Show staged changes instead of unstaged ones.",
                },
                "path": {
                    "type": "string",
                    "description": "Optional file or folder inside the repository.",
                },
            },
        },
        handler=handler,
    )


def build_git_tools(roots: list[Path]) -> list[NativeTool]:
    """The read-only Git tools, or nothing when no root is allowed."""
    if not roots:
        return []
    return [_git_status_tool(roots), _git_log_tool(roots), _git_diff_tool(roots)]
