"""Terminal visual system, TTY/NO_COLOR handling, cursor safety, and actionable error surfaces.

Follows the `beautiful-cli-design` contract:
- Semantic 4-role ANSI palette (1 accent `cyan` + `green`/`yellow`/`red` + `bold`/`dim`)
  that stays legible in both dark and light terminal themes and avoids "Rainbow Vomit".
- Non-color symbol fallbacks (`✓`, `⚠`, `✗`, `●`, `○`) paired with every status.
- Strict `NO_COLOR`, `TERM=dumb`, `--color=auto|always|never`, and non-TTY pipe support.
- Errors and warnings routed exclusively to `stderr` with concrete remediation hints.
- Meaningful, documented exit codes and anti-"Ghost Cursor" cleanup on interrupts.
"""

from __future__ import annotations

import atexit
import contextlib
import os
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import IO, Any, Literal

from rich import box
from rich.console import Console
from rich.padding import Padding
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.segment import Segment
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from tico_llm.cli.i18n import t

ColorMode = Literal["auto", "always", "never"]
WidthTier = Literal["narrow", "medium", "wide"]

# Meaningful, documented exit codes (distinguishes failure classes for scripts & CI)
EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_UNAVAILABLE = 4
EXIT_INTERRUPTED = 130

# Disciplined semantic theme (ANSI-native so both light & dark terminals render cleanly)
#
# The roles here are the same words styles.css uses - accent, ok, warn, err,
# muted, strong - so the desktop and the terminal describe one palette without
# sharing a line of code. What they deliberately do NOT share is the value.
# The desktop accent is teal #0f766e; this one stays the ANSI name `cyan`,
# already the same family. Pinning the hex would be a regression dressed as
# alignment: an ANSI name lets the user's own scheme pick the shade, while
# truecolor overrides it and fights a light background or a custom palette.
# Alignment is by role, not by hex.
SEMANTIC_THEME = Theme(
    {
        "accent": "cyan",
        "accent.bold": "bold cyan",
        "ok": "green",
        "ok.bold": "bold green",
        "warn": "yellow",
        "warn.bold": "bold yellow",
        "err": "red",
        "err.bold": "bold red",
        "muted": "dim",
        "strong": "bold",
        # Chat-flow roles: telemetry that must recede, and the user's own echo
        "meta": "dim italic",
        "user": "bold",
    }
)


# --- Wordmark ---------------------------------------------------------
# Four rows of two-column strokes. The width matters more than the height:
# the mascot was dropped from the chat header because three rows of Block
# Elements fuse into a smudge in a terminal font, and a one-column stroke is
# exactly what fuses. Two columns stay separable at any sane font size.
WORDMARK_ROWS = 4

_WORDMARK_LETTERS = {
    "T": ("██████", "  ██  ", "  ██  ", "  ██  "),
    "I": ("██████", "  ██  ", "  ██  ", "██████"),
    "C": ("██████", "██    ", "██    ", "██████"),
    "O": ("██████", "██  ██", "██  ██", "██████"),
}


def wordmark(text: str = "TICO") -> list[str]:
    """Render ``text`` as four rows of block letters.

    Unknown characters become blank columns rather than raising: a wordmark is
    decoration, and decoration must never be the reason a chat fails to open.
    """
    blank = ("      ",) * WORDMARK_ROWS
    letters = [_WORDMARK_LETTERS.get(ch.upper(), blank) for ch in text]
    return [" ".join(letter[row] for letter in letters) for row in range(WORDMARK_ROWS)]


# --- Tico, the Tico mascot -------------------------------------------
# A pocket-sized pebble: five columns, four chamfered corners, one eye.
# The silhouette never changes; only the middle row does. Kept in sync with
# mascot/tico.html, which renders the same poses to PNG/GIF/MP4.
MASCOT_TOP = " ▄▄▄ "
MASCOT_BOTTOM = " ▀▀▀ "
MASCOT_POSES = {
    "default": "██ ██",
    "blink": "█████",
    "look-left": "█ ███",
    "look-right": "███ █",
    "thinking": "██▄██",
    "excited": "█   █",
}
ASCII_MASCOT_POSES = {
    "default": "[ o ]",
    "blink": "[ - ]",
    "look-left": "[o  ]",
    "look-right": "[  o]",
    "thinking": "[ . ]",
    "excited": "[ O ]",
}
ASCII_MASCOT_TOP = " ___ "
ASCII_MASCOT_BOTTOM = " --- "


@dataclass(frozen=True)
class Symbols:
    """Unicode symbols with automatic ASCII fallback for legacy non-UTF8 codepages."""

    ok: str
    warn: str
    err: str
    active: str
    idle: str
    step: str
    work: str
    bullet: str
    top: str
    bar: str
    branch: str
    bot: str
    sep: str
    # Conversation-flow markers (margin-based layout instead of nested panels)
    dot: str
    spark: str
    user: str
    caret: str
    arrow: str


UNICODE_SYMBOLS = Symbols(
    ok="✓",
    warn="⚠",
    err="✗",
    active="●",
    idle="○",
    step="◇",
    work="◆",
    bullet="•",
    top="┌",
    bar="│",
    branch="├",
    bot="└",
    sep="─",
    dot="▌",
    spark="▞",
    user="›",
    caret="❯",
    arrow="→",
)

ASCII_SYMBOLS = Symbols(
    ok="[ok]",
    warn="[!]",
    err="[x]",
    active="(*)",
    idle="( )",
    step="o",
    work="*",
    bullet="-",
    top="+",
    bar="|",
    branch="+",
    bot="`",
    sep="-",
    dot="*",
    spark="*",
    user=">",
    caret=">",
    arrow="->",
)


def ensure_utf8_streams() -> bool:
    """Configure UTF-8 on Windows PowerShell/CMD streams when possible; return True if UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            with contextlib.suppress(Exception):
                reconf(encoding="utf-8", errors="replace")
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    return "utf" in enc


def env_disables_color() -> bool:
    """Check standard NO_COLOR (non-empty) and TERM=dumb environment contracts."""
    if os.environ.get("NO_COLOR", "") != "":
        return True
    return os.environ.get("TERM", "").lower() == "dumb"


def is_stream_tty(stream: IO[Any]) -> bool:
    if os.environ.get("TERM", "").lower() == "dumb":
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def resolve_use_color(mode: ColorMode, stream: IO[Any]) -> bool:
    if mode == "never":
        return False
    if mode == "always":
        return True
    if env_disables_color():
        return False
    return is_stream_tty(stream)


class CLIContext:
    """Owns stdout/stderr Rich consoles, TTY/pipe state, symbols, and width adaptation."""

    def __init__(
        self,
        color: ColorMode = "auto",
        json_output: bool = False,
        verbose: bool = False,
        width_override: int | None = None,
    ) -> None:
        self.utf8 = ensure_utf8_streams()
        self.sym = UNICODE_SYMBOLS if self.utf8 else ASCII_SYMBOLS
        self.color_mode = color
        self.json_output = json_output
        self.verbose = verbose

        self.stdout_tty = is_stream_tty(sys.stdout) and not json_output
        self.stderr_tty = is_stream_tty(sys.stderr)

        use_out_color = resolve_use_color(color, sys.stdout) and not json_output
        use_err_color = resolve_use_color(color, sys.stderr)

        # Rich reads force_terminal as a tri-state: True forces a terminal, None
        # auto-detects, and False forces *not* a terminal. Passing the boolean
        # directly told Rich "this is not a terminal" on every run that did not
        # say --color always - so it emitted no ANSI at all and, worse, Live
        # never animated: progress bars painted only their final line, after
        # the download they were meant to show had already finished.
        force_out = True if (color == "always" and not json_output) else None
        force_err = True if color == "always" else None

        # Disable Rich's automatic regex highlighter to prevent "Rainbow Vomit" on numbers/paths
        self.out = Console(
            file=sys.stdout,
            theme=SEMANTIC_THEME,
            no_color=not use_out_color,
            force_terminal=force_out,
            highlight=False,
            soft_wrap=not self.stdout_tty,
            width=width_override,
        )
        self.err = Console(
            file=sys.stderr,
            stderr=True,
            theme=SEMANTIC_THEME,
            no_color=not use_err_color,
            force_terminal=force_err,
            highlight=False,
            soft_wrap=not self.stderr_tty,
            width=width_override,
        )

    @property
    def width(self) -> int:
        return max(40, self.out.width or 80)

    @property
    def tier(self) -> WidthTier:
        w = self.width
        if w < 68:
            return "narrow"
        if w <= 104:
            return "medium"
        return "wide"

    @property
    def box_style(self) -> box.Box:
        return box.ROUNDED if self.utf8 else box.ASCII

    def status_badge(self, kind: Literal["ok", "warn", "err", "active", "idle"], label: str) -> str:
        """Format a semantic badge that always pairs color with a non-color symbol."""
        mapping = {
            "ok": (self.sym.ok, "ok"),
            "warn": (self.sym.warn, "warn"),
            "err": (self.sym.err, "err"),
            "active": (self.sym.active, "ok"),
            "idle": (self.sym.idle, "muted"),
        }
        icon, style = mapping[kind]
        return f"[{style}]{icon} {label}[/{style}]"

    def log_line(self, component: str, message: str, *, level: str = "info") -> None:
        """Emit a greppable, stable-prefixed status line (stderr when stdout is piped/JSON)."""
        target = self.err if (not self.stdout_tty or self.json_output) else self.out
        prefix = f"\\[{component}]"
        if level == "warn":
            target.print(f"[warn]{self.sym.warn} {prefix}[/warn] {message}")
        elif level == "error":
            self.err.print(f"[err]{self.sym.err} {prefix}[/err] {message}")
        else:
            target.print(f"[muted]{prefix}[/muted] {message}")

    def render_error(
        self,
        title: str,
        message: str,
        *,
        details: list[str] | None = None,
        fix: str | None = None,
    ) -> None:
        """Render an actionable error surface strictly on stderr."""
        if not self.stderr_tty or env_disables_color():
            self.err.print(f"{self.sym.err} [error] {title}: {message}", markup=False)
            for item in details or []:
                self.err.print(f"  {self.sym.bullet} {item}", markup=False)
            if fix:
                self.err.print(f"  [fix] {fix}", markup=False)
            return

        self.err.print(f"[err.bold]{self.sym.err} {title.strip()}[/err.bold]")

        # Padding keeps wrapped continuation lines aligned under the first one,
        # so a long remediation hint never falls back to column zero.
        def _indented(markup: str) -> None:
            self.err.print(Trimmed(Padding(Text.from_markup(markup), (0, 0, 0, 2))))

        _indented(message.strip())
        for item in details or []:
            _indented(f"[muted]{self.sym.bullet}[/muted] {item}")
        if fix:
            _indented(f'[strong]{t("ui.how_to_fix")}[/strong] [accent]{fix}[/accent]')
        self.err.print()

    def render_warning(self, message: str, *, fix: str | None = None) -> None:
        """Render a concise warning strictly on stderr."""
        suffix = f" ([accent]{fix}[/accent])" if fix else ""
        self.err.print(f'[warn]{self.sym.warn} {t("ui.warning")}[/warn] {message}{suffix}')

    def kv_panel(
        self,
        title: str,
        rows: list[tuple[str, str]],
        *,
        border: str = "accent",
    ) -> None:
        """Render key-value pairs adapting cleanly to 40, 80, and 120 column widths."""
        if not self.stdout_tty:
            self.out.print(f"=== {title} ===")
            for k, v in rows:
                self.out.print(f"{k}: {v}")
            return

        self.out.print(f"[strong]{title}[/strong]")
        if self.tier == "narrow":
            for k, v in rows:
                self.out.print(f"  [muted]{k}[/muted]")
                self.out.print(f"    {v}")
        else:
            grid = Table.grid(padding=(0, 2))
            grid.add_column(style="muted", no_wrap=True)
            grid.add_column(overflow="fold")
            for k, v in rows:
                grid.add_row(k, v)
            self.out.print(grid)
        self.out.print()

    # --- Conversation-flow chrome: margin markers, not nested panels ---

    def flow_block(
        self,
        renderable: Any,
        *,
        marker: str,
        marker_style: str = "accent",
    ) -> Any:
        """Wrap content with a leading margin marker (first line) and hanging indent.

        Returned as a renderable so it can be driven by `rich.live.Live` during
        streaming, instead of being printed immediately.
        """
        grid = Table.grid(padding=(0, 1))
        grid.add_column(no_wrap=True, style=marker_style, vertical="top")
        grid.add_column(overflow="fold")
        grid.add_row(marker, renderable)
        return Trimmed(grid)

    def light_table(self, headers: list[tuple[str, str]]) -> Table:
        """A borderless table: hierarchy from dim headers and spacing, not box art.

        Headers may be empty strings, in which case the header row is dropped
        entirely instead of rendering as a blank line.
        """
        tbl = Table(
            box=None,
            show_edge=False,
            pad_edge=False,
            show_header=any(title for title, _ in headers),
            header_style="muted",
            padding=(0, 1),
        )
        for title, justify in headers:
            tbl.add_column(title, justify=justify)  # type: ignore[arg-type]
        return tbl

    def mascot(self, pose: str = "default") -> list[str]:
        """Tico's three rows, with an ASCII fallback for non-UTF8 codepages."""
        if self.utf8:
            mid = MASCOT_POSES.get(pose, MASCOT_POSES["default"])
            return [MASCOT_TOP, mid, MASCOT_BOTTOM]
        mid = ASCII_MASCOT_POSES.get(pose, ASCII_MASCOT_POSES["default"])
        return [ASCII_MASCOT_TOP, mid, ASCII_MASCOT_BOTTOM]

    def section(self, title: str) -> None:
        """Open a block of related output with a single strong line."""
        if self.stdout_tty:
            self.out.print(f"[strong]{title}[/strong]")

    def hint(self, text: str, *, indent: int = 2) -> None:
        """Print a low-contrast affordance hint aligned under the flow margin."""
        if not self.stdout_tty:
            return
        self.out.print(f"{' ' * indent}[muted]{text}[/muted]")

    def meta_line(self, parts: list[str], *, indent: int = 2) -> None:
        """Print one consolidated telemetry line that recedes behind the content."""
        if not parts or not self.stdout_tty:
            return
        joined = f" {self.sym.bullet} ".join(parts)
        self.out.print(f"{' ' * indent}[meta]{joined}[/meta]")

    # --- Wizard framing, in the same flow language as the chat ---

    def step_open(self, title: str) -> None:
        if self.stdout_tty:
            self.out.print(f"[accent.bold]{self.sym.spark} {title}[/accent.bold]")
        else:
            self.log_line("setup", title)

    def step_info(self, label: str, detail: str | None = None) -> None:
        if self.stdout_tty:
            self.out.print(f"  [strong]{label}[/strong]")
            for line in (detail or "").splitlines():
                self.out.print(f"    [muted]{line}[/muted]")
        else:
            msg = f"{label}: {detail}" if detail else label
            self.log_line("setup", msg)

    def step_done(self, summary: str, next_steps: list[str] | None = None) -> None:
        if not self.stdout_tty:
            self.log_line("setup", summary)
            return
        self.out.print()
        self.out.print(f"[ok.bold]{self.sym.ok} {summary}[/ok.bold]")
        for cmd in next_steps or []:
            self.out.print(f"  [muted]{self.sym.arrow}[/muted] [accent]{cmd}[/accent]")
        self.out.print()


class Trimmed:
    """Render a child without the right-hand padding Rich adds to every cell.

    Rich sizes Markdown and table cells to the full column width, so each line
    ends in spaces. They are invisible on screen and ruin copy-paste, which is
    how people actually get an answer out of a chat TUI. Rendering with
    `pad=False` drops them while leaving styles and wrapping untouched, and it
    works inside `Live` as well as in a plain print.
    """

    def __init__(self, renderable: Any) -> None:
        self.renderable = renderable

    def __rich_console__(self, console: Console, options: Any) -> Any:
        for line in console.render_lines(self.renderable, options, pad=False):
            segments = list(line)
            # Walk back from the end dropping blank segments, then right-strip
            # the last one that still has text. The padding Markdown emits lives
            # inside the segments, so pad=False alone does not reach it.
            while segments:
                last = segments[-1]
                stripped = last.text.rstrip()
                if stripped:
                    segments[-1] = Segment(stripped, last.style, last.control)
                    break
                segments.pop()
            yield from segments
            yield Segment.line()


@dataclass(frozen=True)
class StatusField:
    """One labelled cell of the persistent status line.

    `drop_rank` separates reading order from shrinking order: fields are shown
    in the order they are listed, but the highest rank is dropped first when the
    strip does not fit. Without that split, making a field survive narrow
    terminals would force it to the front of the line, where it may not belong.
    """

    label: str
    value: str
    style: str = "strong"
    drop_rank: int = 0


def render_status_line(ctx: CLIContext, fields: list[StatusField]) -> Text:
    """Build the persistent state strip (mode, model, engine, RAG, context).

    Kept separate from the scroll history: this is current state, not transcript.
    Returns a `Text` so it can feed either `Console.print` or a prompt_toolkit
    bottom toolbar without re-formatting.
    """
    line = Text()
    divider = f" {ctx.sym.bullet} "
    for index, field_item in enumerate(fields):
        if index:
            line.append(divider, style="muted")
        if field_item.label:
            line.append(f"{field_item.label} ", style="muted")
        line.append(field_item.value, style=field_item.style)
    return line


@contextlib.contextmanager
def cursor_guard(ctx: CLIContext) -> Iterator[None]:
    """Prevent 'Ghost Cursor' by restoring cursor visibility on any exit or interrupt."""

    def _restore() -> None:
        with contextlib.suppress(Exception):
            ctx.out.show_cursor(True)
            ctx.err.show_cursor(True)

    atexit.register(_restore)
    try:
        yield
    finally:
        _restore()
        with contextlib.suppress(Exception):
            atexit.unregister(_restore)


#: Seconds between progress lines when there is no terminal to animate.
#: Short enough to prove the download lives, long enough not to spam a log.
_PLAIN_REPORT_SECONDS = 5.0


class HonestDownloadProgress:
    """Spinner while size is unknown; upgrades to bar + ETA only with a real denominator."""

    def __init__(self, ctx: CLIContext) -> None:
        self.ctx = ctx
        self._progress: Progress | None = None
        if ctx.stdout_tty:
            self._progress = Progress(
                SpinnerColumn(style="accent"),
                TextColumn("[strong]{task.description}[/strong]"),
                BarColumn(bar_width=24 if ctx.tier != "narrow" else 12),
                TaskProgressColumn(),
                DownloadColumn(),
                TransferSpeedColumn(),
                TimeRemainingColumn(),
                TimeElapsedColumn(),
                console=ctx.out,
                transient=False,
                refresh_per_second=10,
            )

    def __enter__(self) -> HonestDownloadProgress:
        if self._progress is not None:
            self._progress.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._progress is not None:
            self._progress.stop()

    def run_task(self, label: str) -> tuple[Any, Any]:
        """Return (task_id, callback(done, total)) suitable for streaming downloads."""
        if self._progress is None:
            self.ctx.log_line("download", f"Iniciando: {label}")
            logged_complete = False
            last_report = 0.0

            def _plain_cb(done: int, total: int) -> None:
                """Report periodically, not just at the edges.

                Without a terminal there is no bar to animate, and a multi-GB
                download that prints only "Iniciando" and "Concluido" is
                indistinguishable from one that hung. A line every few seconds
                is the only evidence the user gets that bytes are moving.
                """
                nonlocal logged_complete, last_report
                now = time.monotonic()
                if total > 0 and done >= total:
                    if not logged_complete:
                        logged_complete = True
                        self.ctx.log_line(
                            "download", f"Concluido: {label} ({total / 1e9:.2f} GB)"
                        )
                    return
                if now - last_report < _PLAIN_REPORT_SECONDS:
                    return
                last_report = now
                if total > 0:
                    pct = 100.0 * done / total
                    self.ctx.log_line(
                        "download",
                        f"{label}: {pct:.0f}% ({done / 1e9:.2f} de {total / 1e9:.2f} GB)",
                    )
                else:
                    self.ctx.log_line("download", f"{label}: {done / 1e9:.2f} GB ate agora")

            return None, _plain_cb

        task_id = self._progress.add_task(f"{self.ctx.sym.work} {label}", total=None)

        def _rich_cb(done: int, total: int) -> None:
            assert self._progress is not None
            if total > 0:
                self._progress.update(task_id, total=total, completed=done)
            else:
                # No content-length: keep the bar indeterminate - a percentage
                # here would be invented - but still advance `completed`, so
                # the DownloadColumn counts real bytes. Updating nothing at all
                # froze the display at zero for the whole download, which reads
                # as a hang and is what made people kill `tico setup`.
                self._progress.update(task_id, completed=done)

        return task_id, _rich_cb

    def mark_done(self, task_id: Any, message: str) -> None:
        if self._progress is None or task_id is None:
            self.ctx.log_line("download", message)
            return

        task = self._progress.tasks[task_id]
        if not task.total or task.total <= 0:
            # Nothing was downloaded - the file was already on disk. Closing
            # the bar needs a denominator, and the only honest one is none:
            # inventing total=1 printed "100% 1/1 bytes ?", claiming a
            # transfer that never happened. Drop the bar and keep the line.
            self._progress.remove_task(task_id)
            self.ctx.out.print(f"[ok]{self.ctx.sym.ok}[/ok] {message}")
            return

        self._progress.update(
            task_id,
            completed=task.total,
            description=f"[ok]{self.ctx.sym.ok}[/ok] {message}",
        )
