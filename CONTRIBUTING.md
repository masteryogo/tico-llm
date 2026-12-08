# Contributing to Tico

Thanks for wanting to help. This document covers how to get a working
environment, what the project expects from a change, and the two or three
places where the setup is genuinely non-obvious.

Discussion happens in English or Brazilian Portuguese — use whichever you are
comfortable with. Code, comments and commit messages are in English.

## Ground rules

- **Open an issue before a large change.** Small fixes can go straight to a PR.
- **Every change keeps the suite green.** `pytest`, `ruff`, and — if you touched
  `desktop/` — `npm run typecheck`, `npm run lint` and `cargo test`.
- **Behaviour changes need a test.** Especially anything touching memory
  budgeting, routing, authentication or downloads.
- **Do not widen the security surface silently.** See
  [Security-sensitive areas](#security-sensitive-areas).

## Python environment

Python 3.11 or newer.

```bash
git clone https://github.com/masteryogo/tico-llm.git
cd tico-llm
uv venv && uv pip install -e ".[docs,dev]"      # or python -m venv + pip
```

Run everything the CI runs:

```bash
pytest
ruff check tico_llm tests scripts
python scripts/check_version_sync.py
```

`check_version_sync.py` exists because the version lives in `pyproject.toml`
but the Tauri app repeats it in three manifests that nothing else keeps in
step. Bump all of them together.

## Desktop app

The desktop client is Tauri v2 (Rust) + React (TypeScript).

```bash
cd desktop
npm install
npm run tauri dev
```

```bash
npm run typecheck        # tsc --noEmit
npm run lint             # eslint, zero warnings allowed
npm run build            # tsc && vite build
cd src-tauri && cargo test --lib
```

### Picking a Rust toolchain on Windows

This is the step that wastes an afternoon. Rust's Windows targets are not
interchangeable, and the error you get (`unable to find library -lgcc_eh`) does
not say which one you need.

| What you have installed | Toolchain to use |
| --- | --- |
| Visual Studio / VS Build Tools (`link.exe`) | `stable-x86_64-pc-windows-msvc` |
| LLVM-MinGW (UCRT, `clang`-based) | `stable-x86_64-pc-windows-gnullvm` |
| Classic MinGW-w64 (GCC, `libgcc`) | `stable-x86_64-pc-windows-gnu` |

```bash
rustup toolchain install stable-x86_64-pc-windows-gnullvm   # example
cargo +stable-x86_64-pc-windows-gnullvm test --lib
```

Two more Windows gotchas:

- If `cargo` reports `link: extra operand ...`, the `link` it found is GNU
  coreutils (from Git Bash), not MSVC's linker. Build from a Developer prompt,
  or put the MSVC toolchain ahead on `PATH`.
- `tauri-build` requires `src-tauri/icons/icon.ico` on Windows. Regenerate the
  whole icon set with `npx tauri icon ../mascot/assets/tico.png` if you change
  the mascot.

Linux needs `webkit2gtk` and `libayatana-appindicator`; macOS needs Xcode
command line tools. See the
[Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).

## Project layout

```
tico_llm/core/      Daemon, routing, hardware detection, runtime, RAG, storage
tico_llm/cli/       Typer CLI, chat UI, Textual TUI, message catalog
desktop/src/         React frontend
desktop/src-tauri/   Rust shell: daemon discovery and supervision
tests/               pytest suite
scripts/             Repository maintenance helpers
```

A rule worth knowing: **`tico_llm/core/` is a library**. It raises typed
exceptions from `core/errors.py` with English messages and never prints. All
user-facing wording lives in the presentation layers (`tico_llm/cli/`,
`desktop/src/`). Keep it that way — it is what makes translation possible.

## Translation

The CLI reads its strings from `tico_llm/cli/i18n.py`: one dictionary per
locale, keyed by dotted names, resolved at import so Typer's help text comes out
translated. The desktop mirrors this in `desktop/src/i18n.ts`.

```python
from tico_llm.cli.i18n import t

ui.render_error(t("setup.model_not_found_title"), t("setup.model_not_found_detail", model_id=x))
```

Rules:

- Both catalogs must have **identical key sets**. A test enforces this.
- Use named placeholders (`{model_id}`), never positional or f-string splicing —
  word order differs between languages.
- Adding a language means adding a dictionary and extending `Locale`. Please
  translate every key; a partial catalog falls back to English per-key, which
  reads worse than a consistent English UI.

Test either language with `TICO_LANG=en` or `TICO_LANG=pt-BR`.

### Translating the interactive session

**This is open, and a good first contribution.** The command surface
(`tico --help`, errors, tables) is translated. The interactive chat session
is not: `tico_llm/cli/chat_ui.py` and `tico_llm/cli/tui_*.py` still hold their
Brazilian Portuguese strings inline — roughly 240 of them, most spliced into
f-strings alongside Rich markup.

It was left out of the initial pass deliberately: a bulk find-and-replace there
produces a UI that compiles, passes tests, and looks broken, because the markup
and the copy are interleaved and there is no visual test. Please migrate it in
small, reviewable chunks — one screen or one command group per PR — and include
a screenshot of both languages.

## Security-sensitive areas

Changes in these files need extra care and a test:

- `core/auth.py` — the rule that an exposed bind requires a token is not
  overridable by design. Do not add an escape hatch.
- `core/verify.py` — digest checks on downloaded binaries and weights.
- `core/fsguard.py` — confinement of caller-supplied paths.
- `core/local_runtime.py` — archive extraction; the tar `data` filter and the
  containment check are load-bearing, not decoration.
- `desktop/src-tauri/src/lib.rs` — the `/health` identity handshake exists so
  the app never sends conversations to whatever happens to hold port 8000.

If you believe you have found a vulnerability, do not open a public issue — see
[SECURITY.md](SECURITY.md).

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/):
  `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
- One logical change per PR. A PR that renames things *and* fixes a bug is two
  PRs.
- Describe what you verified, not only what you wrote.
- Update `CHANGELOG.md` under `[Unreleased]` for user-visible changes.

## Adding a model to the catalog

Entries live in `tico_llm/core/catalog.py`. Please include the architecture
fields (`n_layers`, `n_kv_heads`, `head_dim`, `max_context`) — they are used for
exact KV-cache memory estimation, and a wrong value makes the anti-swap
guarantee lie. Pin `hf_revision` to a commit SHA and set `sha256` when you can:
`main` is a mutable ref, and the same URL can serve different weights later.

## Code of conduct

Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
