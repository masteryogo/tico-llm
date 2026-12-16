# Tico Technical Reference

This document is the factual reference for Tico's HTTP API, CLI commands,
configuration settings, and error codes.

- New to Tico? Start with the [User Guide](user-guide.md).
- Want to understand why things are built this way? See [Architecture](architecture.md).

*[Leia em português](referencia.md)*

## Contents

- [HTTP API](#http-api)
  - [Authentication and trust boundary](#authentication-and-trust-boundary)
  - [Endpoints](#endpoints)
  - [Chat completions (`/v1/chat/completions`)](#chat-completions-v1chatcompletions)
  - [Routing headers and response metadata](#routing-headers-and-response-metadata)
  - [Error responses](#error-responses)
- [CLI Reference](#cli-reference)
  - [Global options](#global-options)
  - [Commands](#commands)
- [Configuration and environment variables](#configuration-and-environment-variables)
  - [Environment variables](#environment-variables)
  - [Persisted settings (`~/.tico/config.json`)](#persisted-settings-ticoconfigjson)

---

## HTTP API

The daemon listens on `http://127.0.0.1:8000` by default and exposes an
interactive OpenAPI schema at `http://127.0.0.1:8000/docs`.

### Authentication and trust boundary

- **Loopback (`127.0.0.1`, `::1`, `localhost`)**: unauthenticated by default
  (protected by a DNS-rebinding `Host` check). Pass `tico serve --auth` to
  require a token even on loopback.
- **Non-loopback (e.g. `0.0.0.0`)**: a bearer token is mandatory and cannot be
  disabled (`--no-auth` is refused). Send:

```http
Authorization: Bearer <token>
```

`GET /health` is always public so clients can verify that a Tico daemon is
listening on the port and check whether `auth_required` is `true`.

### Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Public identity probe (`service`, `version`, `auth_required`) |
| `GET` | `/api/status` | Hardware summary, local runtime status, active download progress, provider statuses |
| `GET` | `/api/catalog` | Curated GGUF catalog with swap-safe runtime plans for this machine |
| `GET` | `/v1/models` | OpenAI-compatible model list (local catalog + configured cloud tiers) |
| `POST` | `/v1/chat/completions` | OpenAI-compatible chat completions (streaming SSE or JSON) |
| `POST` | `/api/local/start` | Start `llama-server` (`model_id`, `auto_download`) |
| `POST` | `/api/local/stop` | Stop `llama-server` and release memory |
| `GET` | `/api/config` | Public configuration (API keys masked as `*_configured` booleans) |
| `PATCH` | `/api/config` | Update persisted settings or set/clear (`""`) cloud API keys |
| `GET` | `/api/conversations` | List saved conversations |
| `POST` | `/api/conversations` | Create a conversation (`{"title": "..."}`) |
| `GET` | `/api/conversations/{id}/messages` | List messages in a conversation |
| `PATCH` | `/api/conversations/{id}` | Rename a conversation (`{"title": "..."}`) |
| `DELETE` | `/api/conversations/{id}` | Delete a conversation |
| `GET` | `/api/rag/documents` | List indexed RAG documents |
| `POST` | `/api/rag/ingest/text` | Ingest raw text (`{"title", "source", "text"}`) |
| `POST` | `/api/rag/ingest/path` | Ingest a file or directory (`{"path", "recursive": true}`); confined to `TICO_RAG_ROOTS` when exposed |
| `DELETE` | `/api/rag/documents/{id}` | Delete an indexed document |
| `POST` | `/api/rag/search` | Query the local RAG index (`{"query", "top_k": 5}`) |
| `GET` | `/api/devdocs/catalog` | Every docset DevDocs publishes, each flagged `installed` and `too_large`. **Needs the internet**: answers `503` `devdocs_offline` otherwise |
| `GET` | `/api/devdocs/installed` | Docsets indexed locally, with their document and chunk counts |
| `POST` | `/api/devdocs/index` | Start indexing a docset (`{"slug"}`); returns the job. `409` `devdocs_busy` while another runs |
| `GET` | `/api/devdocs/job` | Progress of the single indexing job (`phase`, bytes, entries) |
| `POST` | `/api/devdocs/cancel` | Stop the running job; what was already indexed stays |
| `DELETE` | `/api/devdocs/{slug}` | Remove an indexed docset and everything it put in the index |

### Chat completions (`/v1/chat/completions`)

Accepts standard OpenAI chat-completion fields (`model`, `messages`, `stream`,
`temperature`, `top_p`, `max_tokens`, plus any extra pass-through parameters)
and optional Tico extensions:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `model` | `string` | `"auto"` | `"auto"`, a catalog ID (e.g. `"qwen2.5-7b-q4"`), or prefixed target (`local/...`, `groq/...`, `gemini/...`, `openrouter/...`) |
| `mode` | `"auto" \| "local" \| "cloud_free"` | `null` | Per-request routing mode override (also accepted via `X-Tico-Mode` header; precedence: body `mode` → `X-Tico-Mode` → persisted default) |
| `use_rag` | `bool` | `false` | Retrieve relevant chunks from the local RAG index before generating |
| `rag_top_k` | `int` (`1..20`) | `4` | Number of RAG chunks to inject when `use_rag` is `true` |
| `conversation_id` | `string \| null` | `null` | Persist user and assistant turns to the given conversation in SQLite |
| `use_tools` | `bool` | `false` | Run the server-side agentic tool loop (requires `tools_enabled` in config) |
| `interactive` | `bool` | `false` | Streaming only: emit an approval event for `ask` verdicts instead of denying headlessly |
| `language` | `str` | `null` | Locale tag of the calling UI (`pt-BR`, `en`). Declares the answer's language instead of leaving the model to infer it |
| `reasoning_effort` | `"none" \| "low" \| "medium" \| "high" \| null` | `null` | Per-request reasoning effort override (defaults to `reasoning_effort` in config). Controls thinking budget and `chat_template_kwargs.enable_thinking` on hybrid models (e.g. Qwen3) |
| `thinking_budget` | `int \| null` (`>= 0`) | `null` | Explicit thinking token ceiling for the streaming budget guard (`0` disables the cap) |
| `auto_compact` | `bool \| null` | `null` | Per-request override for automatic KV-cache-safe context compaction (`auto_compact_context` in config) |

Example with `curl`:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Tico-Mode: local" \
  -d '{
    "model": "auto",
    "messages": [{"role": "user", "content": "Summarize our refund policy"}],
    "use_rag": true,
    "rag_top_k": 4
  }'
```

### Routing headers and response metadata

Every `/v1/chat/completions` response includes HTTP headers so standard OpenAI
clients can inspect routing without parsing custom JSON fields:

| Header | Example | Meaning |
| --- | --- | --- |
| `X-Tico-Provider` | `local` / `groq` / `gemini` / `openrouter` | Engine that produced the answer |
| `X-Tico-Model` | `qwen2.5-7b-q4` | Exact model identifier used |
| `X-Tico-Mode` | `auto` / `local` / `cloud_free` | Effective routing mode |
| `X-Tico-Fallback` | `true` / `false` | Whether a fallback occurred after a prior attempt failed or hit `429` |

In addition, Tico attaches a `tico` object (containing `provider`, `model`,
`mode`, `fallback_used`, `attempts`, `latency_ms`) — and `rag_sources` when RAG
matched documents — to the JSON response body (or to the first SSE `data:`
chunk when `stream: true`). When the model emits `<think>...</think>` blocks or
native `reasoning_content`, Tico separates them into `delta.reasoning_content`
(streaming) or `message.reasoning_content` (non-streaming) while keeping
`content` clean. When context compaction triggers, Tico attaches `tico_context`
(JSON body or dedicated SSE `data:` event) with `before_tokens`,
`after_tokens`, `folded_tool_results`, `dropped_turns`, and `ctx_size`.

### Tool use (MCP host)

With `tools_enabled` set in config, a request with `use_tools: true` runs the
agentic loop server-side: Tico advertises the available tools to the model,
executes each call it requests under the permission policy, and loops until the
model answers (or `tool_max_iterations` is reached, after which it forces a
text-only answer). The MCP SDK is needed: `pip install 'tico-llm[tools]'`.

Tools come from two sources:

- **Native** (`tico` provider): `rag_search` (your ingested documents) and
  `search_docs` (offline DevDocs, indexed via `tico tools index-docs`). When
  `tool_fs_roots` is set, four file tools appear — `read_file`,
  `list_directory`, `find_file` (locate a file by name) and `search_text`
  (read-only grep inside workspace files, ranking source definitions ahead of
  `tests/` and `docs/`) — each confined to those roots. With no roots they are
  absent: no
  filesystem access at all, the safe default. These need no Node or external server.
- **MCP servers** you list in `mcp_servers`; each is launched over stdio and its
  tools are namespaced `<server>-<tool>`.

**Permission policy.** Every call is classified `read` / `write` / `exec` by its
name and resolved to `allow` / `ask` / `deny`:

- `read` → `allow`; `write` and `exec` → `ask`.
- `ask` becomes an interactive prompt when `interactive: true` on a stream;
  otherwise (headless) it is denied unless the tool is set to `allow` in
  `tool_overrides`.
- When `tool_fs_roots` is set, any path argument outside those roots is denied,
  reads included.
- Decisions are appended to `tool_audit.log` in the data directory.

**Streaming events.** With `stream: true`, the SSE body carries one event per
tool call before the final answer:

```
data: {"tico_tool_step": {"tool": "fs-read_file", "access": "read", "permission": "allow", "executed": true, ...}}
data: {"tico_tool_approval": {"id": "ab12…", "tool": "fs-write_file", "access": "write", "reason": "...", "arguments_keys": ["path"]}}
data: {"choices": [{"delta": {"content": "..."}}], "tico": {...}}
data: [DONE]
```

A non-streaming request instead returns the final body with a `tico_tool_steps`
array. The `X-Tico-Tools: true` header marks a tool-loop response.

**Approving a tool (interactive).** When a `tico_tool_approval` event arrives,
allow or deny it:

```bash
curl -s http://127.0.0.1:8000/v1/tool_approvals/ab12... \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

The loop resumes with the decision. A client disconnect or a 120-second timeout
denies the pending call.

### Error responses

Domain errors raised by `tico_llm.core` return a structured FastAPI `detail`
payload so clients can localize or handle failures by stable code:

```json
{
  "detail": {
    "code": "model_not_downloaded",
    "message": "Still downloading qwen2.5-7b-q4 (42% done). Weights load automatically once the download finishes."
  }
}
```

| Code | HTTP status | Meaning |
| --- | --- | --- |
| `tico_error` | `400` / `403` / `503` | Generic core error or fallback code (including `403` when `POST /api/rag/ingest/path` targets a path outside `TICO_RAG_ROOTS` on an exposed daemon) |
| `devdocs_offline` | `503` | The DevDocs catalogue could not be reached. The only feature in Tico that needs the internet |
| `devdocs_busy` | `409` | Another docset is already being indexed; one job runs at a time |
| `devdocs_slug` | `400` | The request carried an empty docset slug |
| `runtime_not_ready` | `400` / `503` | Local `llama-server` is not running or still loading |
| `binary_not_found` | `400` / `503` | No `llama-server` binary installed for this platform |
| `model_not_found` | `400` / `503` | Requested model ID does not exist in the catalog |
| `model_not_downloaded` | `400` / `503` | Model weights are not on disk yet (or download is in progress) |

---

## CLI Reference

### Global options

These flags go **before** the subcommand (`tico [OPTIONS] COMMAND`):

| Flag | Default | Description |
| --- | --- | --- |
| `-V`, `--version` | — | Print version and exit immediately |
| `-v`, `--verbose` | `false` | Verbose logs and always-on turn telemetry (`TTFT`, `tok/s`) |
| `--color <auto\|always\|never>` | `auto` | Control ANSI color output |

Running `tico` with no subcommand opens the interactive chat TUI (and starts
the daemon automatically if needed).

### Commands

| Command | Options & arguments | Description |
| --- | --- | --- |
| `tico doctor` | `--coding`, `--json` | Inspect hardware, show anti-swap recommendation and provider status |
| `tico catalog` | `--json` | List curated GGUF models and whether each fits without swapping |
| `tico setup [MODEL]` | `-m/--model`, `--with-embeddings`, `--allow-unverified` | Download `llama-server` + GGUF weights and offer autostart |
| `tico pull <MODEL_ID>` | `--allow-unverified` | Download one specific catalog model (resumable) |
| `tico mode <MODE>` | `auto \| local \| cloud_free` | Set the default routing mode in `config.json` |
| `tico keys` | `--groq`, `--gemini`, `--openrouter` | Save free cloud API keys into `config.json` |
| `tico serve` | `--host`, `-p/--port`, `--mode`, `--auth/--no-auth` | Start the FastAPI daemon (`127.0.0.1:8000` by default) |
| `tico stop` | `--host`, `-p/--port`, `--json` | Stop the running local Tico daemon |
| `tico chat [PROMPT]` | `--url`, `-m/--model`, `--mode`, `--rag`, `--no-autostart`, `--inline`, `--json` | Interactive TUI, or one-shot answer (supports stdin piping) |
| `tico rag add <PATH>` | `--recursive/--no-recursive` | Index a file or directory into SQLite FTS5 |
| `tico rag list` | `--json` | List indexed documents |
| `tico rag search <QUERY>` | `-k/--top-k`, `--json` | Test BM25/hybrid search over indexed documents |
| `tico tools list` | `--json` | List the tools the model can call and their read/write/exec class |
| `tico tools index-docs <DB.JSON>` | `--slug` | Index a DevDocs `db.json` into the offline docs search |
| `tico service install` | `--linger` (Linux) | Register per-user daemon autostart |
| `tico service status` | — | Check whether autostart is registered and the daemon responds |
| `tico service uninstall` | — | Remove per-user autostart entry |
| `tico version` | `--json` | Display version (with mascot in interactive terminals) |

---

## Configuration and environment variables

Settings are loaded from `~/.tico/config.json` and overridden by environment
variables (or a local `.env` file). Any field on `TicoSettings` also accepts
a `TICO_`-prefixed variable (for example, `TICO_PORT=8080`).

### Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `TICO_DATA_DIR` | `~/.tico` | Base directory for models, binaries, SQLite DB, logs and config |
| `TICO_HOST` | `127.0.0.1` | Default daemon bind host |
| `TICO_PORT` | `8000` | Default daemon HTTP port |
| `TICO_LLAMA_HOST` | `127.0.0.1` | Internal `llama-server` bind host |
| `TICO_LLAMA_PORT` | `8081` | Internal `llama-server` port |
| `TICO_EMBED_PORT` | `8082` | Internal embeddings server port |
| `TICO_LLAMA_BIN` | `null` | Explicit path to a custom `llama-server` binary |
| `TICO_AUTH_TOKEN` | — | Daemon bearer token (overrides `~/.tico/daemon_token`) |
| `TICO_RAG_ROOTS` | `null` | OS path-separated allow-list for `POST /api/rag/ingest/path` when exposed |
| `TICO_LANG` | system locale | UI language: `en` or `pt-BR` |
| `TICO_REASONING_EFFORT` | `medium` | Default reasoning effort (`none`, `low`, `medium`, `high`) |
| `TICO_AUTO_COMPACT_CONTEXT` | `true` | Enable automatic KV-cache-safe context compaction |
| `GROQ_API_KEY` | — | Free cloud API key for Groq |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | — | Free cloud API key for Google Gemini |
| `OPENROUTER_API_KEY` | — | Free cloud API key for OpenRouter `:free` |

### Persisted settings (`~/.tico/config.json`)

| Key | Default | Description |
| --- | --- | --- |
| `routing_mode` | `"auto"` | `"auto"`, `"local"`, or `"cloud_free"` |
| `default_local_model` | `null` | Catalog ID to load by default (`null` = hardware recommendation) |
| `prefer_coding` | `false` | Prefer coding-oriented models when auto-selecting |
| `enable_embeddings` | `false` | Enable optional local embeddings alongside FTS5 BM25 |
| `groq_api_key` | `null` | Groq API key (stored in clear text; file is `0600` on POSIX) |
| `gemini_api_key` | `null` | Gemini API key |
| `openrouter_api_key` | `null` | OpenRouter API key |
| `groq_model` | `"llama-3.3-70b-versatile"` | Default Groq model |
| `gemini_model` | `"gemini-2.5-flash"` | Default Gemini model |
| `openrouter_model` | `"meta-llama/llama-3.3-70b-instruct:free"` | Default OpenRouter model |
| `tools_enabled` | `false` | Master switch for tool use (MCP host). Off = pure router |
| `mcp_servers` | `[]` | MCP servers to launch: `{name, command, args, env, cwd, enabled}` each |
| `tool_overrides` | `{}` | Per-tool or glob → `"allow"`/`"ask"`/`"deny"`; where pre-authorisation lives |
| `tool_fs_roots` | `null` | OS path-separated roots confining every file tool (reads included) |
| `tool_max_iterations` | `6` | Max model↔tool round-trips before a text-only answer is forced |
| `reasoning_effort` | `"medium"` | Default reasoning effort (`"none"`, `"low"`, `"medium"`, `"high"`) |
| `auto_compact_context` | `true` | Automatically compact old tool outputs and turns before overflowing local `ctx_size` |
