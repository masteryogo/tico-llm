# Tico Architecture

This document is for people changing Tico, not using it.

- Want to install and use Tico? See the [User Guide](user-guide.md).
- Need endpoint payloads, CLI flags or env vars? See the [Technical Reference](reference.md).

*[Leia em português](arquitetura.md)*

It describes decisions and the reasons behind them. Where a reason has gone
stale, the decision is probably wrong — say so in a pull request rather than
working around it.

## Contents

- [The constraint everything follows from](#the-constraint-everything-follows-from)
- [System shape](#system-shape)
- [Packages](#packages)
- [HTTP surface](#http-surface)
- [Decisions worth knowing](#decisions-worth-knowing)
- [Conventions](#conventions)
- [Development and releasing](#development-and-releasing)

---

## The constraint everything follows from

Tico targets a laptop with 4–8 GB of usable RAM, no Docker, no CUDA toolkit
and no budget. Every design choice below is downstream of that, and most of
them would be wrong on a workstation.

> [!IMPORTANT]
> **A model that would swap is reported, not launched.** Refusing is a feature.
> On the machines Tico exists for, launching anyway does not produce a slow
> answer — it produces a computer that stops responding until the user
> force-reboots it.

---

## System shape

```mermaid
flowchart TD
    CLI["CLI / Textual TUI (Python)"] -->|HTTP| Daemon["Daemon (FastAPI · 127.0.0.1:8000 · OpenAI-compatible)"]
    Desktop["Desktop app (Tauri v2 + React)"] -->|HTTP| Daemon
    Daemon --> Router["HybridRouter (local / auto / cloud_free)"]
    Daemon --> SQLite["SQLite + FTS5 (conversations + RAG index)"]
    Router --> Local["llama-server (local GGUF)"]
    Router --> Cloud["Cloud Free providers (Groq, Gemini, OpenRouter)"]
```

**The daemon is the only thing that holds state.** Both front ends are
clients, and neither can do anything the HTTP API cannot. That is what lets
the TUI and the desktop app disagree about presentation without disagreeing
about behaviour — and it is why a feature added to one and not the other is a
bug in the daemon's API, not a missing port.

---

## Packages

### `tico_llm/core` — the daemon and everything it needs

| Module | Responsibility |
| --- | --- |
| `config.py` | Settings model merging defaults, `~/.tico/config.json`, and `TICO_*` / provider env vars. |
| `errors.py` | Typed core exceptions with stable machine-readable `code` fields and non-empty `describe()`. |
| `locale.py` | Active language resolution (`TICO_LANG` → system locale). |
| `hardware.py` | Cross-platform RAM / CPU / GPU detection. The input to every sizing decision. |
| `catalog.py` | Curated GGUF catalog plus the swap-safe runtime planner (1B to 32B+). |
| `local_runtime.py` | Downloads, verifies and supervises the native `llama-server` (plus `/tokenize` and `active_ctx_size`). |
| `reasoning.py` | Reasoning effort / thinking budget control, hybrid-thinking payload flags, `<think>` stream parser and budget guard. |
| `context.py` | Context budget manager: dynamic head+tail tool truncation and two-stage KV-cache-safe compaction. |
| `router.py` | The hybrid router: `local`, `auto`, `cloud_free`, with `429` rotation and local fallback. |
| `providers.py` | The three free cloud tiers behind one OpenAI-shaped interface. |
| `server.py` | FastAPI app and the whole HTTP surface. |
| `storage.py` | SQLite + FTS5 persistence for conversations and the RAG index. |
| `rag.py` | Local retrieval: BM25 over FTS5, optional embeddings, no PyTorch. |
| `service.py` | Per-user autostart definitions (systemd user unit, LaunchAgent, Windows `Run` key). |
| `verify.py` | Integrity checks for every downloaded byte. |
| `auth.py` | Bearer tokens, required only once the daemon leaves loopback. |
| `fsguard.py` | Confinement for endpoints that take caller-supplied paths. |
| `winjob.py` | Windows Job Objects, so a crash cannot orphan `llama-server`. |

### `tico_llm/tools` — local agentic loop and MCP host

`loop.py` drives the model ↔ tool loop with schema-aware self-correction,
duplicate-call anti-loop protection, `<think>` stripping between turns, and
automatic context compaction. `native.py` provides built-in read-only tools
(`rag_search`, `search_docs`, plus `read_file`, `list_directory`, `find_file`
and ranked `search_text` confined to `tool_fs_roots`). `policy.py`,
`registry.py`, `git.py` and `mcp_client.py` enforce per-tool permissions,
audit logging, read-only Git inspection and external stdio MCP servers.

### `tico_llm/cli` — the terminal

`main.py` is the Typer entry point; `tui_app.py` is the Textual interface and
`chat_ui.py` the rendering layer under it. `i18n.py` holds both languages,
`theme.py` the colours and the wordmark, `stream_pacing.py` block-paced
streaming, and `daemon_entry.py` the windowless `tico-daemon` entry point.

### `desktop/` — the app

React + TypeScript in `src/`, a thin Tauri shell in `src-tauri/`. The Rust
side does what a browser cannot: find and supervise the daemon process. It is
~500 lines and should stay that way — logic that drifts into Rust stops being
testable by the desktop test suite and stops being shared with the CLI.

---

## HTTP surface

```text
GET    /health
GET    /api/status
GET    /api/catalog
GET    /v1/models
POST   /v1/chat/completions          ← OpenAI-compatible, streaming
POST   /api/local/start
POST   /api/local/stop
GET    /api/config
PATCH  /api/config
GET    /api/conversations
POST   /api/conversations
GET    /api/conversations/{id}/messages
PATCH  /api/conversations/{id}
DELETE /api/conversations/{id}
GET    /api/rag/documents
POST   /api/rag/ingest/text
POST   /api/rag/ingest/path
DELETE /api/rag/documents/{id}
POST   /api/rag/search
```

`/v1/chat/completions` being OpenAI-compatible is not a courtesy: it means any
existing client works against Tico unchanged. Routing metadata is therefore
always exposed in HTTP response headers (`X-Tico-Provider`, `X-Tico-Model`,
`X-Tico-Mode`, `X-Tico-Fallback`) for standard SDKs, while rich clients (TUI,
desktop app) can also read the optional `tico` object attached to the JSON
response or first SSE chunk.

See [Technical Reference](reference.md#http-api) for request schemas, headers,
and error payloads.

---

## Decisions worth knowing

### Sizing is measured, never assumed

`hardware.py` reads total and available RAM, CPU features (AVX2/AVX-512) and
GPU VRAM. `catalog.py` turns that into a plan: which model, how many layers on
the GPU, how many CPU threads, what context length, and which KV-cache
quantization. The plan is reported before it is executed, which is what
`tico doctor` prints.

**Available RAM, not total.** Total RAM is what the machine has; available is
what the user is not already using. Sizing against total is how you produce a
model that fits an empty machine and swaps the real one.

### Three guards on downloaded bytes

Tico downloads an executable and multi-gigabyte weights and then runs them.
`verify.py` applies, in order:

1. **Pinned digests** — a `ModelSpec` carries a known SHA-256 and pinned
   `hf_revision` commit SHA.
2. **Upstream digests** — HuggingFace serves the LFS object's SHA-256 in
   `X-Linked-Etag`; it is compared against what was actually written.
3. **Trust on first use** — binaries have no published checksum, so the first
   download's digest goes into `bin/manifest.json`, and a later download that
   differs is **reported instead of silently executed**.

The third is weaker than the first two and says so. It is not security
theatre: it converts a silent substitution into a visible one.

### The reasoning & agentic harness is built for small context windows

Small local models (1B–8B on 4–16 GB machines) fail differently from frontier
cloud models: they run out of `ctx_size` after two verbose tool outputs, trap
themselves inside runaway `<think>` loops, or repeat the same failing tool call
until the iteration budget burns out. Tico's harness addresses those failure
modes directly (informed by the external reference in
[`docs/research/frontier-apis/`](research/frontier-apis/README.md)):

- **Separated & budgeted reasoning (`core/reasoning.py`)** — `ThinkingStreamParser`
  splits inline `<think>...</think>` blocks and native `reasoning_content`
  deltas from visible tokens, caps thinking at a safe fraction (35%) of
  `ctx_size` via `reasoning_effort` / `thinking_budget`, and strips prior
  turns' `<think>` blocks from loop history so chain-of-thought never crowds
  out later turns. Hybrid models like Qwen3 receive
  `chat_template_kwargs.enable_thinking` automatically.
- **KV-cache-safe compaction (`core/context.py`)** — `ContextBudgetManager`
  truncates single tool results preserving head (65%) + tail (35%), folds
  older `tool_result` outputs first (Stage 1), and only drops oldest atomic
  `assistant(tool_calls) + tool` turn pairs when still over 75% of `ctx_size`
  (Stage 2). It **never mutates the leading `system` message**, keeping
  `llama-server`'s KV-cache prefix warm across iterations.
- **Guardrailed tool execution (`tools/loop.py`, `tools/native.py`)** — missing
  required arguments return structured self-correction errors naming expected
  keys; identical repeated calls are blocked by an anti-loop guard; `search_text`
  ranks source definitions ahead of `tests/` and `docs/`; and invalid directory
  lookups hint the configured `tool_fs_roots`.

### Authentication is conditional, and that is deliberate

On loopback the caller is already a local user who can read those files
anyway, so requiring a token would be ceremony. `require_auth_for_host`
encodes the actual rule: **binding to a non-loopback address requires a
token.** The token lives in a `0600` file under the data directory, so it
never transits argv or the environment by default.

`fsguard.py` follows the same shape: `POST /api/rag/ingest/path` stays
permissive on loopback and confines reads to `TICO_RAG_ROOTS` once the daemon
is exposed. Both modules encode "who can already do this?" rather than a flat
policy.

### Windows cannot be trusted to clean up

`llama-server` holds gigabytes resident. On POSIX a dying parent leaves it
reparented but reachable, and the recorded-PID sweep in `local_runtime`
collects it. On Windows there is no such relationship: kill the daemon
uncleanly — crash, Task Manager, hard shutdown — and `llama-server` simply
survives, pinning that RAM until someone notices.

The sweep catches it, but only on the *next* start. On a 4 GB machine the gap
is precisely the failure Tico exists to prevent. `winjob.py` therefore assigns
every child to a Windows Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`:
the kernel enforces the cleanup whether the process exits, crashes or is
killed. **No code of ours has to run.** That is the property worth having.

### Autostart uses the `Run` key, not the Task Scheduler

The scheduler can be refused outright by group policy or MDM, with an error
that blames permissions the user appears to have. `HKCU\...\Run` is the user's
own hive and cannot be refused that way.

The price is stated rather than hidden: the `Run` key does not restart the
daemon after a crash, which the scheduler did. It also partly took that back,
ending tasks with `TerminateProcess` and orphaning `llama-server` — see above.

`tico-daemon` is a separate entry point under `[project.gui-scripts]` so
Windows launches it in the GUI subsystem and no console window flashes at
sign-in. That subsystem hands the process no standard streams, so the entry
point redirects `stdout`/`stderr` to `~/.tico/logs/daemon.log` before
importing anything that logs — line-buffered, so a hang does not swallow the
lines explaining it, and appended, so a restart does not erase the crash.

---

## Conventions

### Names describe roles, not values

`--accent`, not `--cobalt`. `--radius-panel`, not `--radius-md`. `.icon-btn`,
not `.theme-toggle`. A name tied to its current value becomes a lie the first
time the value changes, and the rename never happens.

### Alignment is by role, not by hex

The desktop pins `#0f766e`; the terminal keeps the ANSI name `cyan`. Pinning
truecolor in a terminal overrides the user's own scheme and fights light
backgrounds. Same role, different mechanism, deliberately.

### Both languages, enforced

Every user-visible string lives in `i18n.py` (CLI) or `i18n.ts` (desktop).
`copyKeysAreUsed.test.mjs` scans for keys that are declared but never used —
an orphan key passes EN/PT parity while its hardcoded twin sits in the JSX,
which is worse than a missing key, because a missing key fails to compile.

Its allowlist polices itself: an entry claims a key cannot be found by the
scan, and once the key *is* found the claim is false and the entry has to go.
Otherwise the list stops naming known exceptions and starts naming what nobody
checked.

### Contrast is checked, not reviewed

`contrast.test.mjs` computes WCAG ratios from sRGB relative luminance for the
token pairs that matter, in both themes. Colour chosen by eye is colour nobody
measured.

---

## Development and releasing

```bash
uv sync --all-extras
uv run pytest -q
uv run ruff check tico_llm tests scripts
uv run python scripts/check_version_sync.py

cd desktop
npm ci && npm run typecheck && npm run lint && npm test && npm run build
cd src-tauri && cargo test --lib
```

Tests run under `TICO_LANG=en` in CI so assertions never depend on the
runner's language — but the suite passes in `pt-BR` too, and a change that
breaks one locale breaks the product for half its users.

**The version lives in six files**, two of them lockfiles, because the project
is a package inside its own dependency graph. `scripts/check_version_sync.py`
is the guard; CI runs it. Do not bump by hand and hope.

### Releasing

Tagging `v*` is the only trigger — the tag is the release decision, and it is
what the PyPI upload and the GitHub Release attach to. The workflow creates
one draft, builds installers on three platforms into it, and publishes only
once every one has landed. A release published before the matrix finishes is a
download page that lies.
