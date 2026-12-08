# Tico

**Run a real LLM on the computer you already have.** Tico sizes the model
to your free RAM so it never swaps, serves it behind an OpenAI-compatible API,
and falls back to free cloud tiers only when you let it.

*[Leia em português](README.pt-BR.md)*

[![CI](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml/badge.svg)](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

---

## Why this exists

Most "run an LLM locally" guides assume a workstation. Tico assumes the
opposite: a laptop with 4–8 GB of usable RAM, no Docker, no CUDA toolkit, and
no budget. It measures what the machine actually has, then picks the largest
model that fits **with the operating system still breathing**.

- **No swap, by construction.** It reads total/available RAM, CPU features
  (AVX2/AVX-512) and GPU VRAM, then locks `ctx_size` and quantizes the KV cache
  (`Q8_0`/`Q4_0` with Flash Attention) so the chosen model stays inside a safe
  budget. A model that would page to disk is reported, not launched.
- **No Docker, no toolchain.** It downloads a pre-built `llama-server` binary
  for your platform and backend (CPU / Vulkan / CUDA / Metal), plus the GGUF
  weights. CUDA builds bundle the matching cuDART, so no CUDA Toolkit install.
- **Your machine first, the cloud only if you ask.** `local` never leaves the
  device. `auto` and `cloud_free` try free tiers (Groq → Gemini → OpenRouter
  `:free`) and fall back to local on `429`. Every response says which engine
  answered.
- **RAG without PyTorch.** SQLite FTS5 with BM25 (accent-aware), plus optional
  embeddings served by `llama-server` itself.

## Install

Requires **Python 3.11+**. Works on Linux, macOS and Windows.

```bash
git clone https://github.com/masteryogo/tico-llm.git
cd tico-llm

# with uv (fast)
uv venv && uv pip install -e ".[docs,dev]"

# or with pip
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[docs,dev]"
```

> `[docs]` adds PDF ingestion via `pypdf`. `[dev]` adds pytest and ruff.

## Quick start

```bash
tico doctor     # what this machine can run, and why
tico setup      # fetch llama-server + the recommended GGUF
tico chat       # start talking (starts the daemon for you)
```

That is the whole happy path. `chat` starts the daemon automatically, so you do
not need a second terminal.

### The rest of the commands

| Command | What it does |
| --- | --- |
| `tico doctor` | Hardware report, recommended model, provider status |
| `tico catalog` | Every curated model and whether it fits without swapping |
| `tico setup [model]` | Download the runtime binary and weights |
| `tico pull <model>` | Download one specific model (resumable) |
| `tico mode <auto\|local\|cloud_free>` | Set the default routing mode |
| `tico keys --groq ... --gemini ... --openrouter ...` | Store free API keys |
| `tico serve` | Run the OpenAI-compatible daemon |
| `tico chat [prompt]` | Interactive TUI, or a one-shot answer |
| `tico rag add <path>` | Index files into the local RAG |
| `tico rag list` / `rag search <query>` | Inspect and query the index |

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

Responses carry `X-Tico-Provider`, `-Model`, `-Mode` and `-Fallback`
headers, plus a `tico` object in the JSON body, so you always know whether
the answer came from your GPU or from a free cloud tier.

## Security model

The daemon reads local files, starts processes and stores API keys. Read this
before exposing it.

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
  recorded on first download and a later change is refused rather than executed.
  `--allow-unverified` is the explicit opt-out.
- **Archives.** Extraction rejects path traversal and uses the `data` tar
  filter, which blocks escaping symlinks, device nodes and setuid bits.
- **Filesystem reads.** `POST /api/rag/ingest/path` is unrestricted on loopback.
  On an exposed daemon it is disabled until you allow-list directories through
  `TICO_RAG_ROOTS`.
- **Secrets at rest.** `~/.tico/` is `0700` and `config.json` is `0600` on
  POSIX. Keys are stored in clear text — treat the data directory accordingly.

Found a vulnerability? See [SECURITY.md](SECURITY.md).

## Configuration

Settings live in `~/.tico/config.json` and are overridable by environment
variables.

| Variable | Effect |
| --- | --- |
| `TICO_DATA_DIR` | Move models, binaries, database and config elsewhere |
| `TICO_AUTH_TOKEN` | Daemon bearer token (overrides the token file) |
| `TICO_RAG_ROOTS` | Allow-listed ingestion roots, OS path-separated |
| `TICO_LLAMA_BIN` | Use your own `llama-server` build |
| `TICO_LANG` | CLI language: `en` or `pt-BR` (default: system locale) |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Cloud fallbacks |

## Terminal session

`tico chat` opens a flowing TUI: answers are marked in the margin (`▌`)
rather than boxed, the composer is pinned to the footer, and the transcript
keeps one line per turn.

```
Tico v0.1.0 • /help para comandos

❯ o que é quantização q4?

▌ Quantização q4 guarda cada peso em cerca de 4 bits em vez de 16, o que reduz
  a memória para aproximadamente um quarto ao custo de um pouco de qualidade.

modo auto • ● qwen2.5-3b-q4 • ctx 12% • ○ RAG off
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
| `Ctrl+C` | Interrupt generation without ending the session |
| `Ctrl+D` or `/sair` | End the session |

The status line shows `ctx N%` — how much of the context window the conversation
occupies. It turns yellow at 70% and red at 90%, before the conversation starts
losing its own beginning. `/new` starts over. Type `/help` for every command.

> **Note:** the command surface (`--help`, errors, tables) is translated; the
> interactive session's own strings are still Brazilian Portuguese only. See
> [CONTRIBUTING.md](CONTRIBUTING.md#translating-the-interactive-session).

## Desktop app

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

## Tico, the mascot

<img src="mascot/assets/tico.png" width="320" alt="Tico, the Tico mascot">

**Tico** is an AI core the size of a pebble: it thinks on your own machine and
only calls the cloud when it has to. He is drawn in Block Elements
(`U+2580–U+259F`), so he renders the same in the terminal and in the assets:

```
 ▄▄▄     ▄▄▄     ▄▄▄
██ ██   ██▄██   █   █
 ▀▀▀     ▀▀▀     ▀▀▀
 idle   thinking  ready
```

He shows up in `tico version`, with room around him. Not in the chat
header: three rows of block characters squeezed beside text blur together in a
terminal font, and a blur greets you worse than nothing. There the header is a
single line.

## Development

```bash
pytest                            # Python test suite
ruff check tico_llm tests        # lint
python scripts/check_version_sync.py

cd desktop && npm run typecheck && npm run lint && npm run build
cd desktop/src-tauri && cargo test --lib
```

Contributions are welcome — start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © João Pedro
