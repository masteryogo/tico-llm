# Tico

**Run a real LLM on the computer you already have.** Tico sizes the model
to your free RAM so it never swaps, serves it behind an OpenAI-compatible API,
and falls back to free cloud tiers only when you let it.

[![CI](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml/badge.svg)](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

[![English Docs](https://img.shields.io/badge/DOCS-English-0f766e?style=for-the-badge&labelColor=2d2d2d)](docs/user-guide.md)
[![Português Docs](https://img.shields.io/badge/DOCS-Portugu%C3%AAs-0f766e?style=for-the-badge&labelColor=2d2d2d)](README.pt-BR.md)

## Documentation

| Guide | Audience | What it covers |
| --- | --- | --- |
| **[User Guide](docs/user-guide.md)** ([PT-BR](docs/guia-do-usuario.md)) | End users | Installing, routing modes, desktop app, RAG, data directory, troubleshooting |
| **[Technical Reference](docs/reference.md)** ([PT-BR](docs/referencia.md)) | Integrators & devs | HTTP API, headers, error codes, CLI flags, environment variables |
| **[Architecture](docs/architecture.md)** ([PT-BR](docs/arquitetura.md)) | Contributors | System shape, reasoning & agentic harness, design decisions, conventions, release process |
| **[Frontier APIs Research](docs/research/frontier-apis/README.md)** | Contributors & researchers | External reference study of OpenAI, Anthropic, Gemini and Qwen patterns that informed Tico's local harness |
| **[Contributing](CONTRIBUTING.md)** | Contributors | Dev setup, tests, Windows Rust toolchains, i18n, adding models |
| **[Security](SECURITY.md)** | Operators & researchers | Trust boundaries, hardening, vulnerability reporting |

---

## Why Tico exists

Most "run an LLM locally" guides assume a workstation. Tico assumes the
opposite: a laptop with 4–8 GB of usable RAM, no Docker, no CUDA toolkit, and
no budget. It measures what the machine actually has, then picks the largest
model that fits **with the operating system still breathing**.

> [!IMPORTANT]
> **Anti-swap guarantee.** Tico measures available RAM (not total RAM), CPU
> features (AVX2/AVX-512), and GPU VRAM, then locks `ctx_size` and quantizes
> the KV cache (`Q8_0`/`Q4_0` with Flash Attention) so the model stays inside a
> safe budget. **A model that would page to disk is reported, not launched.**

- **No Docker, no toolchain.** Downloads a pre-built `llama-server` binary for
  your platform and backend (CPU / Vulkan / CUDA / Metal), plus the GGUF
  weights. CUDA builds bundle the matching cuDART, so no CUDA Toolkit install
  is needed.
- **Your machine first, the cloud only if you ask.** `local` never leaves the
  device. `auto` and `cloud_free` try configured free tiers (Groq → Gemini →
  OpenRouter `:free`, rotating past `429` cooldowns) and always fall back to
  `local`. When no cloud keys are configured, Tico stays 100% local. Every
  response says which engine answered.
- **RAG without PyTorch.** SQLite FTS5 with BM25 (accent-aware), plus optional
  embeddings served by `llama-server` itself.

---

## Installation

Requires **Python 3.11+**. Works on Linux, macOS and Windows.

```bash
pipx install tico-llm          # recommended: isolated, on your PATH
uv tool install tico-llm       # same thing, with uv
pip install tico-llm           # or straight into the current environment
```

Add PDF ingestion with the `docs` extra: `pipx install "tico-llm[docs]"`.

To try it without installing anything permanent:

```bash
uvx --from tico-llm tico doctor
```

Then run the guided setup:

```bash
tico setup
```

`tico setup` will:
1. Measure your hardware (available RAM, CPU flags, GPU VRAM) and compute a swap-safe budget.
2. Download the matching `llama-server` binary and record its SHA-256 digest.
3. Download and verify the recommended GGUF weights (resumable).
4. Optionally register per-user autostart so the daemon is ready on sign-in.

### Desktop app

Installers for Linux, macOS and Windows are attached to each
[release](https://github.com/masteryogo/tico-llm/releases). The app is a thin
Tauri v2 + React shell around the daemon and does **not** bundle Python, so
install the CLI above and run `tico setup` first.

> [!NOTE]
> The installers are not code-signed yet, so Windows SmartScreen (*More info* →
> *Run anyway*) and macOS Gatekeeper (right-click → *Open*) will warn on first
> launch.

### From source

```bash
git clone https://github.com/masteryogo/tico-llm.git
cd tico-llm
uv venv && uv pip install -e ".[docs,dev]"
```

---

## Quick start

```bash
tico doctor     # what this machine can run, and why
tico setup      # fetch llama-server + the recommended GGUF
tico            # start talking (starts the daemon for you)
```

With no arguments, `tico` opens the interactive TUI and starts the daemon
automatically, so you do not need a second terminal. For a one-shot prompt or
piped input:

```bash
tico chat "explain q4 quantization in two sentences"
cat error.log | tico chat "what caused this error?"
```

### CLI commands

| Command | What it does |
| --- | --- |
| `tico` / `tico chat [prompt]` | Interactive TUI, or a one-shot answer (supports stdin) |
| `tico doctor` | Hardware report, anti-swap recommendation, provider status |
| `tico catalog` | Every curated model and whether it fits without swapping |
| `tico setup [model]` | Download the runtime binary and weights |
| `tico pull <model>` | Download one specific model (resumable, SHA-256 verified) |
| `tico mode <auto\|local\|cloud_free>` | Set the default routing mode |
| `tico keys --groq ... --gemini ... --openrouter ...` | Store free cloud API keys |
| `tico serve` | Run the OpenAI-compatible daemon |
| `tico service install\|status\|uninstall` | Manage per-user autostart |
| `tico rag add <path>` | Index files or folders into the local RAG |
| `tico rag list` / `tico rag search <query>` | Inspect and query the local RAG index |
| `tico version` / `tico --version` / `-V` | Print version and exit |

See the [Technical Reference](docs/reference.md#cli-reference) for every flag
and option.

---

## Autostart

`tico setup` offers to register autostart at the end, so you only run setup
once and Tico is there from then on. You can also manage it later:

```bash
tico service install     # start on every sign-in
tico service status      # registered? responding?
tico service uninstall   # undo it
```

Tico installs a **user agent**, not a system service: the daemon reads
`~/.tico` for your configuration, keys and auth token, and on Windows it needs
a real desktop session to reach the GPU. A root/SYSTEM service would have
neither, so autostart happens at sign-in.

| Platform | What gets written | Managed by |
| --- | --- | --- |
| Linux | `~/.config/systemd/user/tico.service` | `systemctl --user` |
| macOS | `~/Library/LaunchAgents/dev.tico.daemon.plist` | `launchctl` |
| Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`Tico`) | User `Run` key (`tico-daemon`, no console window) |

On Linux, add `--linger` if you want the daemon up before anyone signs in, for
a headless box you reach over the network:

```bash
tico service install --linger   # runs loginctl enable-linger
```

> [!TIP]
> **Autostart costs very little.** It only launches the lightweight FastAPI
> daemon; `llama-server` and the multi-GB weights are still loaded lazily on
> the first request that actually needs the local model.

> [!NOTE]
> On Windows, the `Run` key is never blocked by group policy or MDM (unlike
> Task Scheduler), and `tico-daemon` runs in the GUI subsystem so no console
> flashes at sign-in (logs go to `~/.tico/logs/daemon.log`). The trade-off is
> that Windows does not auto-restart the daemon after a crash. `llama-server`
> is bound to a Windows Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), so
> the kernel cleans it up automatically if the daemon exits or crashes.

---

## Use it as an OpenAI endpoint

The daemon speaks the OpenAI chat-completions API at
`http://127.0.0.1:8000/v1`, so existing SDKs work unchanged:

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="not-needed")
resp = client.chat.completions.create(
    model="auto",                      # or a specific catalog id
    messages=[{"role": "user", "content": "Why does q4 quantization save memory?"}],
)
print(resp.choices[0].message.content)
```

Responses carry `X-Tico-Provider`, `X-Tico-Model`, `X-Tico-Mode` and
`X-Tico-Fallback` headers, plus a `tico` metadata object in the JSON body (or
first SSE chunk when streaming), so you always know whether the answer came
from your machine or from a free cloud tier.

Full endpoint contracts, RAG parameters and error codes live in
[docs/reference.md](docs/reference.md).

---

## Security model

> [!WARNING]
> The daemon reads local files, starts subprocesses and stores API keys.
> Read this section and [SECURITY.md](SECURITY.md) before binding to a
> non-loopback address.

- **Loopback is the trust boundary.** Bound to `127.0.0.1`, the daemon accepts
  unauthenticated requests: any caller is already a local user. Bound to
  anything else, a **bearer token is mandatory** and cannot be disabled —
  `--no-auth` on a non-loopback host is refused.
- **Tokens.** Generated on first exposed start into `~/.tico/daemon_token`
  (mode `0600`), or supplied via `TICO_AUTH_TOKEN`. Clients send
  `Authorization: Bearer <token>`.
- **Downloads are verified.** GGUF files are checked against the catalog's
  pinned SHA-256 or the digest HuggingFace advertises; a mismatch discards the
  file. The `llama-server` archive has no published checksum, so its digest is
  recorded on first download (`bin/manifest.json`) and a later change is
  refused rather than executed. `--allow-unverified` is the explicit opt-out.
- **Archives.** Extraction rejects path traversal and uses the `data` tar
  filter, which blocks escaping symlinks, device nodes and setuid bits.
- **Filesystem reads.** `POST /api/rag/ingest/path` is unrestricted on loopback.
  On an exposed daemon it is disabled until you allow-list directories through
  `TICO_RAG_ROOTS`.
- **Secrets at rest.** `~/.tico/` is `0700` and `config.json` is `0600` on
  POSIX. Keys are stored in clear text — treat the data directory accordingly.

Found a vulnerability? See [SECURITY.md](SECURITY.md).

---

## Configuration

Settings live in `~/.tico/config.json` and can be overridden by environment
variables:

| Variable | Effect |
| --- | --- |
| `TICO_DATA_DIR` | Move models, binaries, database and config elsewhere |
| `TICO_AUTH_TOKEN` | Daemon bearer token (overrides `~/.tico/daemon_token`) |
| `TICO_RAG_ROOTS` | Allow-listed ingestion roots, OS path-separated |
| `TICO_LLAMA_BIN` | Use your own `llama-server` build |
| `TICO_LANG` | CLI language: `en` or `pt-BR` (default: system locale) |
| `TICO_REASONING_EFFORT` | Default thinking effort: `none`, `low`, `medium` (default), or `high` |
| `TICO_AUTO_COMPACT_CONTEXT` | Auto-compact old tool outputs/turns before overflowing `ctx_size` (default: `true`) |
| `GROQ_API_KEY` | Free cloud fallback (Groq) |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Free cloud fallback (Google Gemini) |
| `OPENROUTER_API_KEY` | Free cloud fallback (OpenRouter `:free`) |

### Internal structure

Everything Tico stores lives under `~/.tico/` (or `TICO_DATA_DIR`):

```text
~/.tico/
├── config.json         # Routing mode, preferences, and API keys (0600 on POSIX)
├── daemon_token        # Generated bearer token for non-loopback binds (0600)
├── tico.db             # SQLite database: conversations + FTS5 RAG index
├── chat_history        # Terminal prompt history
├── bin/
│   ├── llama-server    # Downloaded runtime binary
│   └── manifest.json   # TOFU SHA-256 digest of the runtime archive
├── models/             # Downloaded GGUF weights (re-downloadable)
└── logs/
    └── daemon.log      # Append-only daemon stdout/stderr log
```

---

## Terminal session

`tico` (or `tico chat`) opens a flowing Textual TUI: answers are marked in the
margin (`▌`) rather than boxed, the composer is pinned to the footer, and the
transcript keeps one line per turn.

```text
Tico v0.4.0 • /help for commands

❯ what is q4 quantization?

▌ Q4 quantization stores each weight in roughly 4 bits instead of 16, cutting
  memory usage to about a quarter at a small quality trade-off.

mode auto • ● qwen2.5-3b-q4 • ctx 12% • ○ RAG off
──────────────────────────────────────────────────────────────────────────────
❯
```

While a response is pending, the indicator names the step in progress instead of
a generic spinner — connecting, routing, loading the model. The telemetry line
(`TTFT`, `tok/s`) only appears when a turn was unusual: a fallback, a cloud
provider, an interrupt, or a wait over 10 seconds. Use `tico -v chat` to
always see it.

| Key | Action |
| --- | --- |
| `↑` / `↓` | Message history (persisted in `~/.tico/chat_history`) |
| `/` | Command menu with autocompletion |
| `@` | File path completion (useful with `/rag add`) |
| `\` at end of line | Continue the message on the next line |
| `Ctrl+M` | Open model picker |
| `Ctrl+B` | Toggle sidebar (hardware, RAG, conversations) |
| `Ctrl+N` | Start a new conversation |
| `Ctrl+L` | Clear transcript |
| `F1` | Open help |
| `Esc` | Interrupt generation or dismiss modal |
| `Ctrl+Q` / `Ctrl+D` | Quit session |

The status line shows `ctx N%` — how much of the context window the conversation
occupies. It turns yellow at 70% and red at 90%, before the conversation starts
losing its own beginning. `/new` starts over. Type `/help` for every command.

---

## Desktop app (development)

A Tauri v2 + React client lives in `desktop/`. It resolves the daemon through
the Rust shell, verifies that whatever answers on the port really is Tico
before sending anything to it, and presents the token when the daemon requires
one.

```bash
cd desktop
npm install
npm run tauri dev
```

Prerequisites: Node.js 20+, Rust, a C toolchain and a webview runtime. See
[CONTRIBUTING.md](CONTRIBUTING.md#desktop-app) — the Rust toolchain choice is
not obvious on Windows.

---

## Tico, the mascot

<img src="mascot/assets/tico.png" width="320" alt="Tico, the Tico mascot">

**Tico** is an AI core the size of a pebble: it thinks on your own machine and
only calls the cloud when it has to. He is drawn in Block Elements
(`U+2580–U+259F`), so he renders the same in the terminal and in the assets:

```text
 ▄▄▄     ▄▄▄     ▄▄▄
██ ██   ██▄██   █   █
 ▀▀▀     ▀▀▀     ▀▀▀
 idle   thinking  ready
```

He shows up in `tico version`, with room around him. Not in the chat header:
three rows of block characters squeezed beside text blur together in a
terminal font, and a blur greets you worse than nothing.

The chat header carries the **wordmark** instead, four rows of two-column
strokes beside three lines of facts. The lesson behind dropping the mascot was
about stroke width, not about having a mark: a one-column stroke is exactly
what fuses, and two columns stay separable at any sane font size. A narrow
terminal still gets the single line.

---

## Development

```bash
pytest                            # Python test suite
ruff check tico_llm tests scripts # lint
python scripts/check_version_sync.py

cd desktop && npm run typecheck && npm run lint && npm test && npm run build
cd desktop/src-tauri && cargo test --lib
```

Contributions are welcome — start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © João Pedro
