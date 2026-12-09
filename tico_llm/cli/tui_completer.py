"""Fuzzy `/` slash-command and `@file` workspace completion + context attachment engine."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from tico_llm.cli.i18n import t

TriggerKind = Literal["slash", "file"]

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "target",
    "dist",
    "build",
    ".tico",
    ".idea",
    ".vscode",
}

BINARY_EXTENSIONS = {
    ".gguf",
    ".bin",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".pyc",
    ".pyo",
    ".pyd",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".webp",
    ".mp4",
    ".mp3",
    ".wav",
    ".zip",
    ".tar",
    ".gz",
    ".7z",
    ".pdf",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".whl",
}


@dataclass(frozen=True)
class CompletionCandidate:
    kind: TriggerKind
    value: str
    label: str
    description: str
    shortcut: str = ""


@dataclass(frozen=True)
class TriggerMatch:
    kind: TriggerKind
    query: str
    start: int
    end: int


@dataclass(frozen=True)
class AttachedFile:
    rel_path: str
    line_count: int
    byte_count: int
    truncated: bool


@dataclass(frozen=True)
class ResolvedPrompt:
    display_text: str
    llm_text: str
    attachments: list[AttachedFile]


SLASH_CATALOG: list[CompletionCandidate] = [
    CompletionCandidate("slash", "/model", "/model", t("tui.cmd.model"), "Ctrl+M"),
    CompletionCandidate(
        "slash", "/mode", "/mode", t("tui.cmd.mode"), "Tab"
    ),
    CompletionCandidate("slash", "/rag", "/rag", t("tui.cmd.rag"), ""),
    CompletionCandidate(
        "slash", "/rag add ", f'/rag add {t("tui.arg.path")}', t("tui.cmd.rag_add"), ""
    ),
    CompletionCandidate("slash", "/rag list", "/rag list", t("tui.cmd.rag_list"), ""),
    CompletionCandidate("slash", "/status", "/status", t("tui.cmd.status"), ""),
    CompletionCandidate("slash", "/new", "/new", t("tui.cmd.new"), "Ctrl+N"),
    CompletionCandidate(
        "slash", "/sidebar", "/sidebar", t("tui.cmd.sidebar"), "Ctrl+B"
    ),
    CompletionCandidate("slash", "/stop", "/stop", t("tui.cmd.stop"), ""),
    CompletionCandidate("slash", "/clear", "/clear", t("tui.cmd.clear"), "Ctrl+L"),
    CompletionCandidate("slash", "/help", "/help", t("tui.cmd.help"), "F1"),
    CompletionCandidate("slash", "/sair", "/sair", t("tui.cmd.quit"), "Ctrl+Q"),
]

SLASH_SUBCOMMANDS: dict[str, list[CompletionCandidate]] = {
    "/mode": [
        CompletionCandidate("slash", "/mode local", "local", t("tui.cmd.mode_local")),
        CompletionCandidate(
            "slash", "/mode auto", "auto", t("tui.cmd.mode_auto")
        ),
        CompletionCandidate(
            "slash", "/mode cloud_free", "cloud_free", "Groq -> Gemini -> OpenRouter (:free)"
        ),
    ],
    "/rag": [
        CompletionCandidate("slash", "/rag on", "on", t("tui.cmd.rag_on")),
        CompletionCandidate("slash", "/rag off", "off", t("tui.cmd.rag_off")),
        CompletionCandidate("slash", "/rag list", "list", t("tui.cmd.rag_list_short")),
        CompletionCandidate(
            "slash", "/rag add ", f'add {t("tui.arg.path")}', t("tui.cmd.rag_add_short")
        ),
    ],
}


def fuzzy_score(query: str, target: str) -> int | None:
    """Score a candidate against query (higher is better; None means no match)."""
    if not query:
        return 100
    q = query.lower()
    t = target.lower()
    basename = t.rsplit("/", 1)[-1]

    if t == q or basename == q:
        return 1000
    if basename.startswith(q):
        return 850 - len(t)
    if t.startswith(q):
        return 750 - len(t)
    if q in basename:
        return 600 - basename.index(q) * 5 - len(t)
    if q in t:
        return 450 - t.index(q) * 2 - len(t)

    # Subsequence match (e.g. "lrt" -> "local_runtime.py")
    q_idx = 0
    gaps = 0
    for ch in t:
        if q_idx < len(q) and ch == q[q_idx]:
            q_idx += 1
        elif q_idx > 0:
            gaps += 1
    if q_idx == len(q):
        return max(10, 250 - gaps * 3 - len(t))
    return None


class WorkspaceFileScanner:
    """Fast, cached workspace file scanner for `@file` context mentions."""

    def __init__(self, root: Path | None = None, ttl_s: float = 5.0, max_files: int = 1200) -> None:
        self.root = (root or Path.cwd()).resolve()
        self.ttl_s = ttl_s
        self.max_files = max_files
        self._cached: list[str] = []
        self._cached_at: float = 0.0

    def list_files(self) -> list[str]:
        now = time.monotonic()
        if self._cached and (now - self._cached_at) < self.ttl_s:
            return self._cached

        found: list[str] = []
        try:
            for dirpath, dirnames, filenames in os.walk(self.root):
                dirnames[:] = sorted(
                    d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".venv")
                )
                rel_dir = Path(dirpath).resolve().relative_to(self.root)
                for fname in sorted(filenames):
                    if fname.startswith(".") and fname not in {".env.example", ".gitignore"}:
                        continue
                    ext = Path(fname).suffix.lower()
                    if ext in BINARY_EXTENSIONS:
                        continue
                    rel_file = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
                    found.append(rel_file)
                    if len(found) >= self.max_files:
                        break
                if len(found) >= self.max_files:
                    break
        except OSError:
            pass

        self._cached = found
        self._cached_at = now
        return found


def detect_active_trigger(text: str, cursor_offset: int | None = None) -> TriggerMatch | None:
    """Detect whether the cursor is currently inside a `/` command or `@file` mention."""
    pos = len(text) if cursor_offset is None else max(0, min(len(text), cursor_offset))
    prefix = text[:pos]

    # 1. Slash command at the very start of the buffer (single-line command entry)
    if prefix.startswith("/") and "\n" not in prefix:
        if " " not in prefix:
            return TriggerMatch(kind="slash", query=prefix[1:], start=0, end=pos)
        cmd, rest = prefix.split(" ", 1)
        if cmd.lower() in SLASH_SUBCOMMANDS and " " not in rest:
            return TriggerMatch(kind="slash", query=prefix, start=0, end=pos)
        return None

    # 2. `@file` mention anywhere (start of text or preceded by whitespace)
    at_match = re.search(r"(?:^|\s)@([^\s@]*)$", prefix)
    if at_match:
        query = at_match.group(1)
        at_start = pos - len(query) - 1
        return TriggerMatch(kind="file", query=query, start=at_start, end=pos)

    return None


def suggest_completions(
    trigger: TriggerMatch,
    scanner: WorkspaceFileScanner,
    limit: int | None = 8,
) -> list[CompletionCandidate]:
    """Return top ranked `/` or `@file` completion items for the floating popup."""
    if trigger.kind == "slash":
        if " " in trigger.query:
            cmd, sub_q = trigger.query.split(" ", 1)
            pool = SLASH_SUBCOMMANDS.get(cmd.lower(), [])
            scored = []
            for item in pool:
                sc = fuzzy_score(sub_q, item.label)
                if sc is not None:
                    scored.append((sc, item))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            if limit is None:
                return [item for _, item in scored]
            return [item for _, item in scored[:limit]]

        q = trigger.query
        scored = []
        for item in SLASH_CATALOG:
            # Strip leading slash when scoring against query
            sc = fuzzy_score(q, item.value.lstrip("/").strip())
            if sc is not None:
                scored.append((sc, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        if limit is None:
            return [item for _, item in scored]
        return [item for _, item in scored[:limit]]

    # `@file` completion
    effective_limit = limit if limit is not None else 8
    files = scanner.list_files()
    scored_files: list[tuple[int, str]] = []
    for rel_path in files:
        sc = fuzzy_score(trigger.query, rel_path)
        if sc is not None:
            scored_files.append((sc, rel_path))
    scored_files.sort(key=lambda pair: (-pair[0], pair[1]))

    results: list[CompletionCandidate] = []
    for _, rel_path in scored_files[:effective_limit]:
        parent = str(Path(rel_path).parent).replace("\\", "/")
        desc = parent if parent != "." else t("tui.project_root")
        results.append(
            CompletionCandidate(
                kind="file",
                value=f"@{rel_path} ",
                label=f"@{Path(rel_path).name}",
                description=rel_path if parent != "." else desc,
            )
        )
    return results


def apply_completion(text: str, trigger: TriggerMatch, replacement: str) -> tuple[str, int]:
    """Replace the active trigger span with the chosen completion and return (new_text, cursor)."""
    before = text[: trigger.start]
    after = text[trigger.end :]
    if trigger.kind == "slash" and not replacement.endswith(" ") and not after.startswith(" "):
        inserted = replacement
    else:
        inserted = replacement
    new_text = before + inserted + after.lstrip(" ")
    return new_text, len(before) + len(inserted)


_AT_TOKEN_RE = re.compile(r"(?:(?<=^)|(?<=\s))@([A-Za-z0-9_./\\-]+)")


def resolve_at_mentions(
    text: str,
    root: Path | None = None,
    max_bytes_per_file: int = 16_000,
    max_total_bytes: int = 42_000,
) -> ResolvedPrompt:
    """Resolve `@path/to/file` mentions into context blocks safe for local KV windows."""
    base = (root or Path.cwd()).resolve()
    attachments: list[AttachedFile] = []
    context_blocks: list[str] = []
    seen: set[str] = set()
    used_bytes = 0

    for match in _AT_TOKEN_RE.finditer(text):
        raw_rel = match.group(1).rstrip(".,;:!?")
        if not raw_rel:
            continue
        candidate = (base / raw_rel).resolve()
        # Security guard: prevent escaping outside workspace root unless explicitly valid file
        try:
            rel_norm = candidate.relative_to(base).as_posix()
        except ValueError:
            continue
        if rel_norm in seen or not candidate.is_file():
            continue
        if candidate.suffix.lower() in BINARY_EXTENSIONS:
            continue

        seen.add(rel_norm)
        try:
            raw_bytes = candidate.read_bytes()
        except OSError:
            continue

        remaining = max(0, max_total_bytes - used_bytes)
        if remaining <= 0:
            break

        cap = min(max_bytes_per_file, remaining)
        truncated = len(raw_bytes) > cap
        snippet_bytes = raw_bytes[:cap]
        content = snippet_bytes.decode("utf-8", errors="replace")
        line_count = len(raw_bytes.splitlines())
        used_bytes += len(snippet_bytes)

        if truncated:
            content += "\n\n# [... arquivo truncado para preservar janela de contexto local ...]"

        attachments.append(
            AttachedFile(
                rel_path=rel_norm,
                line_count=line_count,
                byte_count=len(raw_bytes),
                truncated=truncated,
            )
        )
        context_blocks.append(
            f'<arquivo path="{rel_norm}" linhas="{line_count}">\n{content}\n</arquivo>'
        )

    if not context_blocks:
        return ResolvedPrompt(display_text=text, llm_text=text, attachments=[])

    joined_files = "\n\n".join(context_blocks)
    llm_text = (
        f"Arquivos anexados pelo usuario no workspace:\n\n{joined_files}\n\n"
        f"Solicitacao do usuario:\n{text}"
    )
    return ResolvedPrompt(display_text=text, llm_text=llm_text, attachments=attachments)
