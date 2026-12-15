"""Locale-aware message catalog for the Tico CLI.

Mirrors the desktop app's ``src/i18n.ts``: one dictionary per locale, keyed by
dotted names, resolved once at import so Typer's option and command help -
which are evaluated at decoration time - come out in the right language.

English is the default; Brazilian Portuguese is selected automatically from the
environment, and ``TICO_LANG`` overrides the detection either way.
"""

from __future__ import annotations

from typing import Any, Final

from tico_llm.core.locale import (
    DEFAULT_LOCALE,
    LANG_ENV_VAR,
    Locale,
    active_locale,
    detect_locale,
)
from tico_llm.core.locale import set_locale as _set_core_locale

__all__ = [
    "CATALOGS",
    "DEFAULT_LOCALE",
    "EN",
    "LANG_ENV_VAR",
    "PT_BR",
    "Locale",
    "active_locale",
    "detect_locale",
    "set_locale",
    "t",
]


EN: Final[dict[str, str]] = {
    # --- app / global ---
    "app.help": (
        "Tico: lightweight local AI (4 GB+ RAM), free hybrid router, and SQLite RAG."
    ),
    "app.global_options": "Global terminal and accessibility options.",
    "app.color_help": "ANSI color control: auto (honors NO_COLOR/TTY), always, or never.",
    "app.json_help": "Structured JSON output.",
    # --- version ---
    "version.help": "Show the Tico version.",
    "version.flag_help": "Show the version and exit.",
    "version.tagline": "Local AI first, free cloud as fallback",
    # --- doctor ---
    "doctor.help": (
        "Inspect hardware, recommend the largest swap-safe LLM, and check providers."
    ),
    "doctor.prefer_coding_help": "Prefer a model specialized in code.",
    "doctor.not_installed": "Not installed (run `tico setup`)",
    # --- doctor panels ---
    "doctor.verbose_help": "Show detailed logs and full tracebacks.",
    "doctor.no_gpu": "{mark} No dedicated GPU (CPU mode)",
    "doctor.panel_hardware": "Hardware & Runtime",
    "doctor.row_system": "System",
    "doctor.row_cpu": "CPU",
    "doctor.row_ram": "RAM",
    "doctor.ram_value": (
        "{free} GB free / {total} GB total (swap-safe budget: [ok]{safe} GB[/ok])"
    ),
    "doctor.row_gpu": "GPU",
    "doctor.row_backend": "Backend / Tier",
    "doctor.avx": "AVX2={avx2}, AVX512={avx512}",
    "doctor.yes": "yes",
    "doctor.no": "no",
    "doctor.offload_full_gpu": "Full GPU",
    "doctor.offload_layers": "{n} GPU layers",
    "doctor.offload_cpu": "CPU",
    "doctor.downloaded": "Downloaded locally",
    "doctor.pending": "Pending (`tico setup {model_id}`)",
    "doctor.panel_recommendation": "Anti-Swap Recommendation",
    "doctor.row_model": "Model",
    "doctor.row_context": "Context / KV",
    "doctor.context_value": "{ctx} tokens {bullet} KV {k}/{v} (~{kv_gb} GB)",
    "doctor.row_execution": "Execution",
    "doctor.execution_value": "{offload} {bullet} {threads} CPU threads",
    "doctor.row_memory": "Est. memory",
    "doctor.memory_value": "{total} GB total (RAM ~{ram} GB, VRAM ~{vram} GB)",
    "doctor.row_gguf": "GGUF status",
    "doctor.panel_router": "Hybrid Router",
    "doctor.row_default_mode": "Default mode",
    "doctor.row_cloud_free": "Cloud Free",
    # --- catalog ---
    "catalog.help": (
        "List catalog GGUF models and show which fit without swapping on this machine."
    ),
    "catalog.recommended_for": " recommended for this hardware (",
    "catalog.safe": "Safe",
    "catalog.swap": "Swap",
    "catalog.downloaded": "Downloaded",
    "catalog.offload_layers_short": "{n}L GPU",
    "setup.next_rag": "tico rag add ./my-files",
    "rag.col_id": "id",
    "rag.col_title": "title",
    "rag.col_chunks": "chunks",
    "rag.col_source": "source",
    "catalog.section": "Tico Catalog",
    "catalog.limit_hint": "tier {tier} {bullet} swap-safe limit {safe} GB",
    "catalog.col_model": "model",
    "catalog.col_size": "size",
    "catalog.col_memory": "memory",
    "catalog.col_ctx": "ctx / kv",
    "catalog.col_offload": "offload",
    "catalog.col_disk": "disk",
    "setup.step_title": "tico setup",
    "setup.hw_detected": "Hardware detected",
    "setup.hw_summary": (
        "{cpu} ({backend}, safe RAM {safe} GB)\n"
        "Target: {model_id} ({size} GB, ctx={ctx}, KV={k}/{v})"
    ),
    "setup.exceeds_budget": "{model_id} ({needed} GB) exceeds the swap-safe margin ({safe} GB).",
    "setup.task_runtime": "Native llama-server runtime ({backend})",
    "setup.runtime_ready": "llama-server ready ({name})",
    "setup.task_model": "Model {model_id} ({size} GB)",
    "setup.model_ready": "Model ready ({name})",
    "setup.task_embeddings": "Local embeddings (150 MB)",
    "setup.embeddings_ready": "Embeddings ready (nomic-embed-text-v1.5)",
    "setup.interrupted": "Setup interrupted. Partial progress (.part) was preserved.",
    "pull.downloading": "Downloading {model_id} ({size} GB)",
    "pull.available": "Model available: {path}",
    "pull.retry_fix": "Try again: `tico pull {model_id}`",
    "mode.arg_help": "Mode: auto, local, or cloud_free.",
    "keys.none_title": "No Key Provided",
    "keys.example": 'Example: `tico keys --groq "gsk_..."`',
    "serve.panel_title": "Tico Daemon v{version}",
    "serve.log_listening": "listening on http://{host}:{port}/v1 (mode={mode})",
    "serve.log_token": "bearer token required; read it from {path} or set {env_var}",
    "rag.section_documents": "Indexed documents",
    # --- setup ---
    "setup.help": "Download the native llama-server binary and the best GGUF for your machine.",
    "setup.model_arg_help": "Optional GGUF model id (default: auto-recommended).",
    "setup.model_opt_help": "GGUF model id (default: auto-recommended).",
    "setup.embeddings_help": "Also download the lightweight embeddings model (~150 MB).",
    "setup.allow_unverified_help": (
        "Accept a download whose checksum was not verified. Only if you accept the risk."
    ),
    "setup.model_not_found_title": "Model Not Found",
    "setup.model_not_found_body": "' does not exist in the catalog.",
    "setup.model_not_found_fix": "Run `tico catalog` to see the available ids.",
    "setup.too_large_fix": "Consider a smaller model from `tico catalog`",
    "setup.download_failed_title": "Setup Download Failed",
    "setup.download_failed_fix": (
        "Check your connection and run `tico setup` again (it resumes where it stopped)."
    ),
    "setup.ready": "Local environment ready to use!",
    "setup.target_dir": "Target: ",
    # --- pull ---
    "pull.help": "Download a specific catalog GGUF model (resumes automatically).",
    "pull.model_arg_help": "Catalog model id.",
    "pull.not_in_catalog": "' is not in the catalog.",
    "pull.list_valid": "List the valid models with `tico catalog`.",
    "pull.paused": "Download paused. Run the command again to resume.",
    "pull.failed_title": "Model Download Failed",
    # --- mode ---
    "mode.help": "Change the default mode of the hybrid router.",
    "mode.changed": "Default mode changed to `",
    # --- keys ---
    "keys.help": "Store free Cloud API keys in ~/.tico/config.json.",
    "keys.groq_help": "Free Groq API key.",
    "keys.gemini_help": "Free Google Gemini API key.",
    "keys.openrouter_help": "Free OpenRouter API key.",
    "keys.need_one": "Pass at least one provider option.",
    "keys.saved": "Keys stored securely in ",
    # --- serve ---
    "serve.help": "Start the local FastAPI daemon (OpenAI-compatible at http://localhost:8000).",
    "serve.host_help": "Daemon bind host.",
    "serve.port_help": "OpenAI-compatible HTTP port.",
    "serve.mode_help": "Override the routing mode (auto|local|cloud_free).",
    "serve.auth_help": "Require a Bearer token. Mandatory (and default) outside 127.0.0.1.",
    "serve.exposed_title": "Exposed Bind Without Authentication",
    "serve.exposed_fix": "Use `--host 127.0.0.1`, or drop `--no-auth`.",
    "serve.auth_label": "Authentication",
    "serve.auth_required": "[ok.bold]Bearer token required[/ok.bold]",
    "serve.auth_waived": "[muted]waived (loopback bind)[/muted]",
    "serve.reachable_warning": "Daemon reachable from outside this machine at ",
    "serve.clients_need_token": "Clients must send `Authorization: Bearer <token>`.",
    "serve.token_at": "Token at ",
    "serve.untrusted_network": (
        "[muted]The daemon reads local files and starts processes. "
        "Only expose it on a trusted network.[/muted]"
    ),
    "serve.stop_hint": "[muted]Press Ctrl+C to stop the server.[/muted]",
    # --- takeover ---
    "serve.takeover_replacing": (
        "Replacing the daemon on port {port}: it serves API v{old}, this build "
        "serves v{new}."
    ),
    "serve.takeover_done": "[ok]Stale daemon stopped[/ok] (pid {pid}).",
    "serve.takeover_failed_title": "Stale Daemon Will Not Release Port {port}",
    "serve.takeover_failed_body": (
        "A Tico daemon serving API v{old} holds port {port} and did not stop "
        "when asked. Attaching to it would mean settings silently ignored."
    ),
    "serve.takeover_failed_fix": "Stop pid {pid} yourself, then start Tico again.",
    "serve.port_busy_title": "Port {port} Already in Use",
    "serve.port_busy_body": (
        "Something that is not Tico answers on port {port}. Tico will not stop "
        "a process it cannot identify."
    ),
    "serve.port_busy_fix": "Free the port, or pass `--port` with another one.",
    "serve.already_running_title": "Tico Is Already Running on Port {port}",
    "serve.already_running_body": (
        "The daemon there serves the same API (v{api}), so it was left alone."
    ),
    "serve.already_running_fix": "Use it as it is, or stop it before starting another.",
    "serve.endpoint_label": "OpenAI endpoint",
    "serve.docs_label": "Swagger docs",
    "serve.mode_label": "Active mode",
    "serve.data_label": "Local data",
    # --- stop ---
    "stop.help": "Stop the running local Tico daemon.",
    "stop.done": "[ok]Daemon stopped[/ok] (pid {pid}).",
    "stop.done_no_pid": "[ok]Daemon stopped[/ok].",
    "stop.not_running": "[muted]No Tico daemon running on {host}:{port}.[/muted]",
    "stop.failed_title": "Daemon Will Not Stop on Port {port}",
    "stop.failed_body": "The Tico daemon on port {port} did not stop when asked.",
    "stop.failed_fix": "Stop pid {pid} yourself.",
    # --- chat ---
    "chat.help": "Open the interactive TUI, or answer a single prompt via pipe/CLI.",
    "chat.prompt_arg_help": "Single prompt (omit for interactive chat).",
    "chat.url_help": "Tico daemon URL.",
    "chat.model_help": "Model (auto, or a specific id).",
    "chat.mode_help": "Mode for this conversation (auto|local|cloud_free).",
    "chat.rag_help": "Query locally indexed documents.",
    "chat.no_autostart_help": "Do not start the daemon automatically when it is stopped.",
    "chat.inline_help": "Use the linear REPL in terminal scrollback instead of the TUI.",
    "chat.json_help": "Return structured JSON (single prompt only).",
    "chat.json_misuse_title": "Invalid Use of --json",
    "chat.json_misuse_body": "`--json` requires a single prompt (argument, or stdin via pipe).",
    "chat.json_misuse_fix": 'Example: `tico chat "Your question" --json`',
    # --- rag ---
    "rag.add_help": "Index a file or folder into the local RAG (SQLite FTS5).",
    "rag.path_arg_help": "File or folder to index into the local RAG.",
    "rag.path_not_found_title": "Path Not Found",
    "rag.path_not_found_body": "Could not locate: ",
    "rag.files_processed": " file(s) processed in ",
    "rag.no_changes": "no changes",
    "rag.ingest_failed_title": "Document Indexing Failed",
    "rag.supported_formats": (
        "Supported formats: .md, .txt, source code and .pdf (with `tico\\[docs]`)."
    ),
    "catalog.recommended_mark": "{mark} recommended for this hardware ({model_id})",
    "setup.model_not_found_detail": "The id '{model_id}' does not exist in the catalog.",
    "setup.target": "Target: {path}",
    "pull.unknown_title": "Unknown Model",
    "pull.unknown_detail": "The model '{model_id}' is not in the catalog.",
    "mode.changed_to": "Default mode changed to `{mode}`",
    "keys.saved_at": "Keys stored securely in {path}",
    "serve.reachable_at": (
        "Daemon reachable from outside this machine at http://{host}:{port}. "
        "Clients must send `Authorization: Bearer <token>`."
    ),
    "serve.token_hint": "Token at {path} (or set {env_var}).",
    "rag.list_help": "List the documents indexed in the local RAG.",
    "rag.search_help": "Search the local index and show the ranked passages.",
    "rag.group_help": (
        "Manage local documents (SQLite FTS5 BM25 + optional embeddings)."
    ),
    "rag.locate_failed": "Could not locate: {path}",
    "rag.check_path_fix": "Check the path you passed and try again.",
    "rag.files_in": "{count} file(s) processed in {path}",
    "rag.chunks": "{count} chunks",
    "rag.indexed": "Indexed: {title} ({detail})",
    "rag.none_for": "No passages found for '{query}'.",
    "rag.hits_header": "{count} passage(s) for '{query}'",
    "rag.query_help": "Query to test the local search.",
    "rag.no_hits": "No passages found for '",
    "rag.index_first": "Index documents first with `tico rag add <path>`",
    "rag.hits_for": " passage(s) for '",
    # --- tools ---
    "tools.group_help": (
        "Inspect the model's tools (MCP servers + DevDocs offline docs)."
    ),
    "tools.list_help": "List the tools currently available to the model.",
    "tools.list_header": "{count} tool(s) available",
    "tools.none": "No tools available.",
    "tools.disabled_note": (
        "Tools are disabled. Set tools_enabled: true in ~/.tico/config.json."
    ),
    "tools.errors_header": "Providers that failed to load:",
    "tools.index_help": "Index a DevDocs db.json file into offline docs search.",
    "tools.path_arg_help": "Path to a db.json already on disk. Omit to download the docset.",
    "tools.slug_help": "Docset slug to tag entries with (e.g. python, rust).",
    "tools.path_not_found_title": "File not found",
    "tools.indexed_docset": "Indexed {count} entries from docset '{slug}'.",
    "tools.fetch_help": "Download the docset db.json from DevDocs before indexing.",
    "tools.fetch_failed": "Could not download docset '{slug}'",
    "tools.fetched": "Downloaded {bytes} bytes for docset '{slug}'.",
    "service.group_help": (
        "Start the daemon automatically when you sign in."
    ),
    "service.install_help": "Register the daemon to start at every sign-in.",
    "service.uninstall_help": "Remove the autostart entry.",
    "service.status_help": "Show whether autostart is registered and responding.",
    "service.linger_help": (
        "Linux only: also start before sign-in (loginctl enable-linger)."
    ),
    "service.unsupported_title": "Autostart is not available here",
    "service.unsupported_fix": "Start the daemon manually with `tico serve`.",
    "service.installed": "Autostart registered. Tico starts when you sign in.",
    "service.install_failed_title": "Could not register autostart",
    "service.install_failed_fix": "Run `tico service status` for the manager output.",
    "service.uninstalled": "Autostart removed. Tico no longer starts on its own.",
    "service.not_registered": "Autostart is not registered.",
    "service.registered": "Autostart is registered ({platform}).",
    "service.definition_at": "Definition: {path}",
    "service.logs_at": "Logs: {path}",
    "service.daemon_up": "Daemon is responding at http://{host}:{port}",
    "service.daemon_down": "Daemon is not responding yet at http://{host}:{port}",
    "service.windows_no_restart_note": (
        "On Windows Tico starts from your own Run key, which needs no admin "
        "rights. It does not restart the daemon if it crashes: that waits for "
        "the next sign-in, or `tico serve`."
    ),
    "service.next_autostart": "tico service status",
    "tui.cmd.model": "Open the visual model picker",
    "tui.cmd.mode": "Switch between local / auto / cloud_free",
    "tui.cmd.rag": "Toggle local RAG, or index a path",
    "tui.cmd.rag_add": "Index a file or folder into SQLite FTS5",
    "tui.cmd.rag_list": "List documents in the RAG index",
    "tui.cmd.status": "Hardware, RAM/VRAM and provider status",
    "tui.cmd.new": "Start a fresh conversation",
    "tui.cmd.sidebar": "Show or hide the side panel",
    "tui.cmd.stop": "Unload the local model and free RAM",
    "tui.cmd.clear": "Clear the messages on screen",
    "tui.cmd.help": "Keyboard shortcuts and commands",
    "tui.cmd.quit": "Quit Tico",
    "tui.cmd.mode_local": "Fully offline, on the local llama-server",
    "tui.cmd.mode_auto": "Smart hybrid with local fallback",
    "tui.cmd.mode_cloud": "Groq -> Gemini -> OpenRouter (:free)",
    "tui.cmd.rag_on": "Query your indexed documents",
    "tui.cmd.rag_off": "Stop querying RAG in this session",
    "tui.cmd.rag_list_short": "List indexed documents",
    "tui.cmd.rag_add_short": "Index a file or folder",
    "tui.arg.path": "<path>",
    "tui.project_root": "project root",
    "tui.modal.close": "Close",
    "tui.modal.model_title": "Select a model (local GGUF and free cloud)",
    "tui.modal.model_filter": "Type to filter (e.g. 3b, coder, groq, gemini)...",
    "tui.modal.help_title": "Shortcuts and commands - Tico",
    "tui.modal.help_footer": "Press Esc or Enter to return to the chat",
    "tui.modal.help_body": (
        "[bold #58a6ff]Keyboard shortcuts[/bold #58a6ff]\n"
        "  [bold]Tab[/bold]          Cycle mode: [bold]local -> auto -> cloud_free[/bold]\n"
        "  [bold]Enter[/bold]        Send message (or accept the popup item)\n"
        "  [bold]Shift+Enter[/bold]  New line in the composer (also [bold]Ctrl+J[/bold])\n"
        "  [bold]Ctrl+M[/bold]       Open the GGUF / cloud model picker\n"
        "  [bold]Ctrl+B[/bold]       Toggle the side panel (RAM, RAG, conversations)\n"
        "  [bold]Ctrl+N[/bold]       New conversation in SQLite\n"
        "  [bold]Ctrl+L[/bold]       Clear the messages on screen\n"
        "  [bold]Esc[/bold]          Stop the current generation, or close a menu\n"
        "  [bold]Ctrl+Q[/bold]       Quit Tico\n"
        "\n"
        "[bold #58a6ff]Commands and context in the composer[/bold #58a6ff]\n"
        "  [bold]@file[/bold]            Fuzzy-find and attach project files\n"
        "  [bold]/model \\[id][/bold]      Open the picker, or load a specific model\n"
        "  [bold]/mode <mode>[/bold]     Set `local`, `auto` or `cloud_free`\n"
        "  [bold]/rag add <path>[/bold]  Index a file or folder into SQLite FTS5 (BM25)\n"
        "  [bold]/stop[/bold]            Stop the local llama-server and free RAM/VRAM"
    ),
    "tui.provider.available": "available",
    "tui.provider.configured": "configured",
    "tui.provider.no_key": "no key",
    "tui.bind.models": "Models",
    "tui.bind.panel": "Panel",
    "tui.bind.new_chat": "New chat",
    "tui.bind.clear": "Clear",
    "tui.bind.help": "Help",
    "tui.bind.stop": "Stop",
    "tui.bind.quit": "Quit",
    "tui.sb.hardware": "HARDWARE & ENGINE",
    "tui.sb.loading": "Loading...",
    "tui.sb.stop_engine": "Stop local engine",
    "tui.sb.rag": "LOCAL RAG (SQLITE FTS5)",
    "tui.sb.docs_count": "0 documents",
    "tui.sb.toggle_rag": "Toggle RAG",
    "tui.sb.conversations": "CONVERSATIONS",
    "tui.sb.new_conversation": "+ New conversation",
    "tui.sb.untitled": "Conversation",
    "tui.hero.hints": (
        "Ask a question, use `@file` to attach project code, or `/` for commands.\n"
        "Shortcuts: Tab mode - Ctrl+M models - Ctrl+B side panel - "
        "Shift+Enter new line - Esc stop"
    ),
    "tui.notice.target_set": "Target set to {model_id}",
    "tui.notice.load_failed": "Failed to load {model_id}: {detail}",
    "tui.notice.downloading": "Downloading {model_id}: {pct}% · {done} of {total} GB",
    "tui.notice.downloading_unsized": "Downloading {model_id}: {done} GB so far",
    "tui.notice.local_ready": "Local model {model_id} ready ({rss} MB RSS)",
    "tui.notice.start_failed": "Could not start {model_id}: {error}",
    "tui.notice.new_chat": "New conversation started",
    "tui.notice.conv_not_found": "Conversation not found",
    "tui.notice.conv_load_failed": "Could not load the conversation: {error}",
    "tui.notice.stop_failed": "Could not stop the local engine: {error}",
    "tui.notice.busy": "Wait, or press Esc to stop the current response",
    "tui.notice.daemon_silent": "Daemon is not responding",
    "tui.notice.hw_line": "{cpu} ({backend}) - RAM free {ram}G - Local: {runtime}",
    "tui.notice.mode_usage": "Use /mode local, /mode auto or /mode cloud_free",
    "tui.notice.mode_set": "Mode set to {mode}",
    "tui.notice.no_docs": "No documents indexed (use /rag add <path>)",
    "tui.notice.rag_docs": "RAG documents: {names}",
    "tui.notice.indexing": "Indexing {path}...",
    "tui.notice.index_failed": "Failed to index: {error}",
    "tui.notice.rag_error": "RAG error: {error}",
    "tui.notice.unknown_command": "Unknown command `{cmd}` - type /help or F1",
    "tui.notice.pick_conversation": "Pick a conversation in the side panel (Ctrl+B closes it)",
    "tui.error.generation_failed": "**Could not generate a response:** `{error}`",
    "tui.tools.approval_title": "Allow tool?",
    "tui.tools.approval_body": "The model wants to run `{tool}` ({access}).",
    "tui.tools.reason": "Reason: {reason}",
    "tui.tools.approval_footer": "y = allow    n = deny",
    "tui.tools.allow": "allow",
    "tui.tools.deny": "deny",
    "tui.tools.step_ran": "> 🔧 ran `{tool}` · {access}\n\n",
    "tui.tools.step_denied": "> ⛔ denied `{tool}` · {access}\n\n",
    "tui.error.connection": "**Daemon connection error:** `{error}`",
    "chat.starting_daemon": "Starting the local daemon at {host}:{port}...",
    "chat.banner": "[strong]Tico[/strong] [muted]v{version} {mode} /help for commands[/muted]",
    "chat.header_mode": "routing: {mode}",
    "chat.header_model": "local: {model}",
    "chat.header_help": "/help for commands",
    "chat.daemon_unavailable": "Daemon unavailable",
    "chat.connect_failed": "Could not connect to {url}: {error}",
    "chat.http_error": "HTTP error {status}",
    "chat.check_doctor": "Run `tico doctor`, or set keys with `tico keys`.",
    "chat.connect_failed_plain": "Could not connect to {url}: {error}",
    "chat.generation_failed": "Generation failed (HTTP {status})",
    "chat.current_mode": "Current mode: {mode}",
    "chat.requested_model": "Requested model: {model}",
    "chat.load_local_hint": "Run `/model` to load a local GGUF, or `/mode local`.",
    "chat.connection_lost": "Lost the connection to the daemon",
    "chat.mode_usage_arg": "/mode [local|auto|cloud_free]",
    "chat.commands": "Commands",
    "chat.ram_line": "{free} GB free / {total} GB (safe limit {safe} GB)",
    "chat.local_engine": "Local engine",
    "chat.mode_target": "Mode / target",
    "chat.mode_now": (
        "Current mode: [accent.bold]{mode}[/accent.bold] "
        "[muted](use `/mode local`, `/mode auto` or `/mode cloud_free`)[/muted]"
    ),
    "chat.invalid_mode": "Invalid mode",
    "chat.value_unknown": "Value '{value}' is not recognized.",
    "chat.mode_usage": "Use `/mode local`, `/mode auto` or `/mode cloud_free`.",
    "chat.mode_changed": "Mode changed to {mode}",
    "chat.catalog_error": "Could not read the catalog",
    "chat.models": "Models",
    "chat.model_back_to_auto": "Model selection is back to `auto`",
    "chat.model_load_failed": "Could not load the model",
    "chat.valid_ids_hint": "See valid ids with `/model`.",
    "chat.model_active": "Model {model} active ({rss} MB RSS)",
    "chat.model_start_error": "Could not start the local model",
    "chat.stop_error": "Could not stop the local engine",
    "chat.engine_stopped": "Local engine stopped; RAM/VRAM released.",
    "chat.rag_on": "Local RAG enabled for this session.",
    "chat.rag_off": "Local RAG disabled for this session.",
    "chat.docs_error": "Could not list the documents",
    "chat.no_docs": "[muted]No documents indexed. Use `/rag add <path>`.[/muted]",
    "chat.index_failed": "Could not index",
    "chat.rag_error": "RAG error",
    "chat.conv_create_error": "Could not create the conversation",
    "chat.history_error": "Could not read the history",
    "chat.unexpected_response": "Unexpected response from the daemon",
    "chat.doctor_hint": "Run `tico doctor` to check the daemon.",
    "chat.no_conversations": "[muted]No saved conversations yet.[/muted]",
    "chat.load_hint": "/load <number> resumes a conversation",
    "chat.conv_not_found": "Conversation not found",
    "chat.conv_resumed": "Conversation resumed ({count} messages)",
    "chat.conv_load_error": "Could not load the conversation",
    "chat.unknown_command": "Unknown command: `{cmd}`",
    "chat.help_hint": "Type `/help` to see the options",
    "chat.help.status": "RAM/VRAM, local engine and providers",
    "chat.help.mode": "Switch routing: local | auto | cloud_free",
    "chat.help.new": "Start a new conversation",
    "chat.help.load": "Resume a conversation by number",
    "chat.help.stop": "Stop the local engine and free RAM",
    "chat.no_prompt": "No prompt given",
    "chat.stdin_empty": "Standard input (stdin) was empty in non-interactive mode.",
    "chat.daemon_offline": "Tico daemon offline",
    "chat.autostart_failed": "Could not connect to, or start, a daemon at {url}.",
    "chat.port_hint": "Check that port 8000 is free, or pass `--url`.",
    "chat.serve_hint": "Run `tico serve` in another terminal to inspect the logs.",
    "chat.exit_hint": "\n[muted]Tip: type `/sair` or press Ctrl+D to leave.[/muted]",
    "chat.interrupted": "interrupted",
    "rag.no_documents": "[muted]No documents indexed. Use `tico rag add <path>`.[/muted]",
    "ui.how_to_fix": "How to fix:",
    "ui.warning": "Warning:",
    "setup.service_help": "Register autostart at the end of setup (or --no-service).",
    "setup.service_prompt": "Start Tico automatically when you sign in?",
}

PT_BR: Final[dict[str, str]] = {
    "app.help": (
        "Tico: IA local leve (4GB+ RAM), roteador híbrido gratuito e RAG em SQLite."
    ),
    "app.global_options": "Opções globais de terminal e acessibilidade.",
    "app.color_help": "Controle de cores ANSI: auto (respeita NO_COLOR/TTY), always ou never.",
    "app.json_help": "Saída estruturada em JSON.",
    "version.help": "Mostra a versão do Tico.",
    "version.flag_help": "Mostra a versão e sai.",
    "version.tagline": "IA local primeiro, nuvem gratuita no fallback",
    "doctor.help": (
        "Inspeciona hardware, recomenda o maior LLM seguro sem swap e verifica provedores."
    ),
    "doctor.prefer_coding_help": "Priorizar modelo especializado em código.",
    "doctor.not_installed": "Não instalado (rode `tico setup`)",
    "doctor.verbose_help": "Exibe logs detalhados e tracebacks completos.",
    "doctor.no_gpu": "{mark} Nenhuma GPU dedicada (modo CPU)",
    "doctor.panel_hardware": "Hardware e runtime",
    "doctor.row_system": "Sistema",
    "doctor.row_cpu": "CPU",
    "doctor.row_ram": "RAM",
    "doctor.ram_value": (
        "{free} GB livre / {total} GB total (orçamento anti-swap: [ok]{safe} GB[/ok])"
    ),
    "doctor.row_gpu": "GPU",
    "doctor.row_backend": "Backend / classe",
    "doctor.avx": "AVX2={avx2}, AVX512={avx512}",
    "doctor.yes": "sim",
    "doctor.no": "não",
    "doctor.offload_full_gpu": "GPU total",
    "doctor.offload_layers": "{n} camadas GPU",
    "doctor.offload_cpu": "CPU",
    "doctor.downloaded": "Baixado localmente",
    "doctor.pending": "Pendente (`tico setup {model_id}`)",
    "doctor.panel_recommendation": "Recomendação Anti-Swap",
    "doctor.row_model": "Modelo",
    "doctor.row_context": "Contexto / KV",
    "doctor.context_value": "{ctx} tokens {bullet} KV {k}/{v} (~{kv_gb} GB)",
    "doctor.row_execution": "Execução",
    "doctor.execution_value": "{offload} {bullet} {threads} threads CPU",
    "doctor.row_memory": "Memória est.",
    "doctor.memory_value": "{total} GB total (RAM ~{ram} GB, VRAM ~{vram} GB)",
    "doctor.row_gguf": "Status GGUF",
    "doctor.panel_router": "Roteador Híbrido",
    "doctor.row_default_mode": "Modo padrão",
    "doctor.row_cloud_free": "Cloud Free",
    "catalog.help": (
        "Lista modelos GGUF do catálogo e indica quais cabem sem swap nesta máquina."
    ),
    "catalog.recommended_for": " recomendado para este hardware (",
    "catalog.safe": "Seguro",
    "catalog.swap": "Swap",
    "catalog.downloaded": "Baixado",
    "catalog.offload_layers_short": "{n}L GPU",
    "setup.next_rag": "tico rag add ./meus-arquivos",
    "rag.col_id": "id",
    "rag.col_title": "título",
    "rag.col_chunks": "trechos",
    "rag.col_source": "fonte",
    "catalog.section": "Catálogo Tico",
    "catalog.limit_hint": "tier {tier} {bullet} limite anti-swap {safe} GB",
    "catalog.col_model": "modelo",
    "catalog.col_size": "tam.",
    "catalog.col_memory": "memória",
    "catalog.col_ctx": "ctx / kv",
    "catalog.col_offload": "offload",
    "catalog.col_disk": "disco",
    "setup.step_title": "tico setup",
    "setup.hw_detected": "Hardware detectado",
    "setup.hw_summary": (
        "{cpu} ({backend}, RAM segura {safe} GB)\n"
        "Alvo: {model_id} ({size} GB, ctx={ctx}, KV={k}/{v})"
    ),
    "setup.exceeds_budget": (
        "{model_id} ({needed} GB) excede a margem anti-swap ({safe} GB)."
    ),
    "setup.task_runtime": "Runtime nativo llama-server ({backend})",
    "setup.runtime_ready": "llama-server pronto ({name})",
    "setup.task_model": "Modelo {model_id} ({size} GB)",
    "setup.model_ready": "Modelo pronto ({name})",
    "setup.task_embeddings": "Embeddings locais (150 MB)",
    "setup.embeddings_ready": "Embeddings prontos (nomic-embed-text-v1.5)",
    "setup.interrupted": "Setup interrompido. O progresso parcial (.part) foi preservado.",
    "pull.downloading": "Baixando {model_id} ({size} GB)",
    "pull.available": "Modelo disponível: {path}",
    "pull.retry_fix": "Tente novamente: `tico pull {model_id}`",
    "mode.arg_help": "Modo: auto, local ou cloud_free.",
    "keys.none_title": "Nenhuma Chave Informada",
    "keys.example": 'Exemplo: `tico keys --groq "gsk_..."`',
    "serve.panel_title": "Tico Daemon v{version}",
    "serve.log_listening": "ouvindo em http://{host}:{port}/v1 (modo={mode})",
    "serve.log_token": "token Bearer exigido; leia em {path} ou defina {env_var}",
    "rag.section_documents": "Documentos indexados",
    "setup.help": "Baixa o binário nativo llama-server e o modelo GGUF ideal para sua máquina.",
    "setup.model_arg_help": "ID opcional do modelo GGUF (padrão: recomendado automaticamente).",
    "setup.model_opt_help": "ID do modelo GGUF (padrão: recomendado automaticamente).",
    "setup.embeddings_help": "Também baixa o modelo leve de embeddings (~150 MB).",
    "setup.allow_unverified_help": (
        "Aceita download sem checksum conferido. Use apenas se souber o risco."
    ),
    "setup.model_not_found_title": "Modelo Não Encontrado",
    "setup.model_not_found_body": "' não existe no catálogo.",
    "setup.model_not_found_fix": "Execute `tico catalog` para ver os IDs disponíveis.",
    "setup.too_large_fix": "Considere um modelo menor em `tico catalog`",
    "setup.download_failed_title": "Falha no Download de Setup",
    "setup.download_failed_fix": (
        "Verifique sua conexão e rode `tico setup` novamente (retoma de onde parou)."
    ),
    "setup.ready": "Ambiente local pronto para uso!",
    "setup.target_dir": "Destino: ",
    "pull.help": "Baixa um modelo GGUF específico do catálogo (com retomada automática).",
    "pull.model_arg_help": "ID do modelo no catálogo.",
    "pull.not_in_catalog": "' não consta no catálogo.",
    "pull.list_valid": "Liste os modelos válidos com `tico catalog`.",
    "pull.paused": "Download pausado. Rode o comando novamente para retomar.",
    "pull.failed_title": "Falha ao Baixar Modelo",
    "mode.help": "Altera o modo padrão do roteador híbrido.",
    "mode.changed": "Modo padrão alterado para `",
    "keys.help": "Salva chaves de API Cloud Free em ~/.tico/config.json.",
    "keys.groq_help": "API key gratuita da Groq.",
    "keys.gemini_help": "API key gratuita do Google Gemini.",
    "keys.openrouter_help": "API key gratuita do OpenRouter.",
    "keys.need_one": "Passe pelo menos uma opção de provedor.",
    "keys.saved": "Chaves salvas com segurança em ",
    "serve.help": "Inicia o daemon local FastAPI (OpenAI-compatible em http://localhost:8000).",
    "serve.host_help": "Host de bind do daemon.",
    "serve.port_help": "Porta HTTP OpenAI-compatible.",
    "serve.mode_help": "Sobrescreve modo de roteamento (auto|local|cloud_free).",
    "serve.auth_help": "Exige token Bearer. Obrigatório (e padrão) fora de 127.0.0.1.",
    "serve.exposed_title": "Bind Exposto Sem Autenticação",
    "serve.exposed_fix": "Use `--host 127.0.0.1` ou remova `--no-auth`.",
    "serve.auth_label": "Autenticação",
    "serve.auth_required": "[ok.bold]token Bearer exigido[/ok.bold]",
    "serve.auth_waived": "[muted]dispensada (bind em loopback)[/muted]",
    "serve.reachable_warning": "Daemon acessível fora desta máquina em ",
    "serve.clients_need_token": "Clientes precisam enviar `Authorization: Bearer <token>`.",
    "serve.token_at": "Token em ",
    "serve.untrusted_network": (
        "[muted]O daemon lê arquivos locais e inicia processos. "
        "Exponha apenas em rede confiável.[/muted]"
    ),
    "serve.stop_hint": "[muted]Pressione Ctrl+C para encerrar o servidor.[/muted]",
    # --- takeover ---
    "serve.takeover_replacing": (
        "Substituindo o daemon da porta {port}: ele serve a API v{old} e esta "
        "versão serve a v{new}."
    ),
    "serve.takeover_done": "[ok]Daemon antigo encerrado[/ok] (pid {pid}).",
    "serve.takeover_failed_title": "Daemon Antigo Não Libera a Porta {port}",
    "serve.takeover_failed_body": (
        "Um daemon Tico que serve a API v{old} ocupa a porta {port} e não parou "
        "quando foi solicitado. Conectar a ele faria suas configurações serem "
        "ignoradas em silêncio."
    ),
    "serve.takeover_failed_fix": "Encerre o pid {pid} manualmente e inicie o Tico de novo.",
    "serve.port_busy_title": "A Porta {port} Já Está em Uso",
    "serve.port_busy_body": (
        "Algo que não é o Tico responde na porta {port}. O Tico não encerra um "
        "processo que não consegue identificar."
    ),
    "serve.port_busy_fix": "Libere a porta, ou passe `--port` com outra.",
    "serve.already_running_title": "O Tico Já Está Rodando na Porta {port}",
    "serve.already_running_body": (
        "O daemon de lá serve a mesma API (v{api}), então foi preservado."
    ),
    "serve.already_running_fix": "Use o que está no ar, ou encerre-o antes de subir outro.",
    "serve.endpoint_label": "Endpoint OpenAI",
    "serve.docs_label": "Swagger Docs",
    "serve.mode_label": "Modo ativo",
    "serve.data_label": "Dados locais",
    "stop.help": "Encerra o daemon local do Tico em execução.",
    "stop.done": "[ok]Daemon encerrado[/ok] (pid {pid}).",
    "stop.done_no_pid": "[ok]Daemon encerrado[/ok].",
    "stop.not_running": "[muted]Nenhum daemon Tico rodando em {host}:{port}.[/muted]",
    "stop.failed_title": "Daemon Não Encerrou na Porta {port}",
    "stop.failed_body": "O daemon Tico na porta {port} não parou quando foi solicitado.",
    "stop.failed_fix": "Encerre o pid {pid} manualmente.",
    "chat.help": "Abre a TUI interativa ou responde um prompt único via pipe/CLI.",
    "chat.prompt_arg_help": "Prompt único (omita para chat interativo).",
    "chat.url_help": "URL do daemon Tico.",
    "chat.model_help": "Modelo (auto ou ID específico).",
    "chat.mode_help": "Modo para esta conversa (auto|local|cloud_free).",
    "chat.rag_help": "Consultar documentos locais indexados.",
    "chat.no_autostart_help": "Não iniciar o daemon automaticamente se estiver parado.",
    "chat.inline_help": "Usar modo REPL linear no scroll do terminal em vez da TUI.",
    "chat.json_help": "Retorna JSON estruturado (apenas com prompt único).",
    "chat.json_misuse_title": "Uso Inválido de --json",
    "chat.json_misuse_body": (
        "O modo `--json` requer um prompt único (argumento ou stdin via pipe)."
    ),
    "chat.json_misuse_fix": 'Exemplo: `tico chat "Sua pergunta" --json`',
    "rag.add_help": "Indexa um arquivo ou pasta no RAG local (SQLite FTS5).",
    "rag.path_arg_help": "Arquivo ou pasta para indexar no RAG local.",
    "rag.path_not_found_title": "Caminho Não Encontrado",
    "rag.path_not_found_body": "Não foi possível localizar: ",
    "rag.files_processed": " arquivo(s) processado(s) em ",
    "rag.no_changes": "sem alterações",
    "rag.ingest_failed_title": "Erro ao Indexar Documento",
    "rag.supported_formats": (
        "Formatos suportados: .md, .txt, código-fonte e .pdf (com `tico\\[docs]`)."
    ),
    "catalog.recommended_mark": "{mark} recomendado para este hardware ({model_id})",
    "setup.model_not_found_detail": "O ID '{model_id}' não existe no catálogo.",
    "setup.target": "Destino: {path}",
    "pull.unknown_title": "Modelo Desconhecido",
    "pull.unknown_detail": "O modelo '{model_id}' não consta no catálogo.",
    "mode.changed_to": "Modo padrão alterado para `{mode}`",
    "keys.saved_at": "Chaves salvas com segurança em {path}",
    "serve.reachable_at": (
        "Daemon acessível fora desta máquina em http://{host}:{port}. "
        "Clientes precisam enviar `Authorization: Bearer <token>`."
    ),
    "serve.token_hint": "Token em {path} (ou defina {env_var}).",
    "rag.list_help": "Lista os documentos indexados no RAG local.",
    "rag.search_help": "Busca no índice local e mostra os trechos ranqueados.",
    "rag.group_help": (
        "Gerencia documentos locais (SQLite FTS5 BM25 + embeddings opcionais)."
    ),
    "rag.locate_failed": "Não foi possível localizar: {path}",
    "rag.check_path_fix": "Verifique o caminho informado e tente novamente.",
    "rag.files_in": "{count} arquivo(s) processado(s) em {path}",
    "rag.chunks": "{count} trechos",
    "rag.indexed": "Indexado: {title} ({detail})",
    "rag.none_for": "Nenhum trecho encontrado para '{query}'.",
    "rag.hits_header": "{count} trecho(s) para '{query}'",
    "rag.query_help": "Consulta para testar a busca local.",
    "rag.no_hits": "Nenhum trecho encontrado para '",
    "rag.index_first": "Indexe documentos antes com `tico rag add <caminho>`",
    "rag.hits_for": " trecho(s) para '",
    # --- tools ---
    "tools.group_help": (
        "Inspeciona as ferramentas do modelo (servidores MCP + docs offline DevDocs)."
    ),
    "tools.list_help": "Lista as ferramentas disponíveis para o modelo agora.",
    "tools.list_header": "{count} ferramenta(s) disponível(is)",
    "tools.none": "Nenhuma ferramenta disponível.",
    "tools.disabled_note": (
        "As ferramentas estão desligadas. Defina tools_enabled: true em ~/.tico/config.json."
    ),
    "tools.errors_header": "Provedores que falharam ao carregar:",
    "tools.index_help": "Indexa um arquivo db.json do DevDocs na busca de docs offline.",
    "tools.path_arg_help": "Caminho para um db.json já em disco. Omita para baixar o docset.",
    "tools.slug_help": "Slug do docset para marcar as entradas (ex.: python, rust).",
    "tools.path_not_found_title": "Arquivo não encontrado",
    "tools.indexed_docset": "Indexadas {count} entradas do docset '{slug}'.",
    "tools.fetch_help": "Baixa o db.json do docset no DevDocs antes de indexar.",
    "tools.fetch_failed": "Não foi possível baixar o docset '{slug}'",
    "tools.fetched": "Baixados {bytes} bytes do docset '{slug}'.",
    "service.group_help": (
        "Inicia o daemon automaticamente quando você entra na sessão."
    ),
    "service.install_help": "Registra o daemon para iniciar a cada login.",
    "service.uninstall_help": "Remove o registro de início automático.",
    "service.status_help": "Mostra se o início automático está registrado e respondendo.",
    "service.linger_help": (
        "So no Linux: inicia também antes do login (loginctl enable-linger)."
    ),
    "service.unsupported_title": "Início automático indisponível aqui",
    "service.unsupported_fix": "Inicie o daemon manualmente com `tico serve`.",
    "service.installed": "Início automático registrado. O Tico sobe quando você entra.",
    "service.install_failed_title": "Não foi possível registrar o início automático",
    "service.install_failed_fix": "Rode `tico service status` para ver a saída do gerenciador.",
    "service.uninstalled": "Início automático removido. O Tico não sobe mais sozinho.",
    "service.not_registered": "O início automático não está registrado.",
    "service.registered": "Início automático registrado ({platform}).",
    "service.definition_at": "Definição: {path}",
    "service.logs_at": "Logs: {path}",
    "service.daemon_up": "O daemon responde em http://{host}:{port}",
    "service.daemon_down": "O daemon ainda não responde em http://{host}:{port}",
    "service.windows_no_restart_note": (
        "No Windows o Tico sobe pela chave Run do seu usuário, que não exige "
        "administrador. Ela não reinicia o daemon se ele cair: isso espera o "
        "próximo logon, ou `tico serve`."
    ),
    "service.next_autostart": "tico service status",
    "tui.cmd.model": "Abrir seletor visual de modelos",
    "tui.cmd.mode": "Alternar entre local / auto / cloud_free",
    "tui.cmd.rag": "Alternar RAG local ou indexar caminho",
    "tui.cmd.rag_add": "Indexar arquivo ou pasta no SQLite FTS5",
    "tui.cmd.rag_list": "Listar documentos no índice RAG",
    "tui.cmd.status": "Hardware, RAM/VRAM e status dos provedores",
    "tui.cmd.new": "Iniciar nova conversa",
    "tui.cmd.sidebar": "Mostrar ou ocultar o painel lateral",
    "tui.cmd.stop": "Descarregar o modelo local e liberar RAM",
    "tui.cmd.clear": "Limpar as mensagens da tela",
    "tui.cmd.help": "Atalhos de teclado e comandos",
    "tui.cmd.quit": "Encerrar o Tico",
    "tui.cmd.mode_local": "Totalmente offline, no llama-server local",
    "tui.cmd.mode_auto": "Híbrido inteligente com fallback local",
    "tui.cmd.mode_cloud": "Groq -> Gemini -> OpenRouter (:free)",
    "tui.cmd.rag_on": "Consultar seus documentos indexados",
    "tui.cmd.rag_off": "Parar de consultar o RAG nesta sessão",
    "tui.cmd.rag_list_short": "Listar documentos indexados",
    "tui.cmd.rag_add_short": "Indexar arquivo ou pasta",
    "tui.arg.path": "<caminho>",
    "tui.project_root": "raiz do projeto",
    "tui.modal.close": "Fechar",
    "tui.modal.model_title": "Selecionar modelo (GGUF local e nuvem gratuita)",
    "tui.modal.model_filter": "Digite para filtrar (ex: 3b, coder, groq, gemini)...",
    "tui.modal.help_title": "Atalhos e comandos - Tico",
    "tui.modal.help_footer": "Pressione Esc ou Enter para voltar ao chat",
    "tui.modal.help_body": (
        "[bold #58a6ff]Atalhos de teclado[/bold #58a6ff]\n"
        "  [bold]Tab[/bold]          Ciclar modo: [bold]local -> auto -> cloud_free[/bold]\n"
        "  [bold]Enter[/bold]        Enviar mensagem (ou aceitar item do popup)\n"
        "  [bold]Shift+Enter[/bold]  Nova linha no composer (também [bold]Ctrl+J[/bold])\n"
        "  [bold]Ctrl+M[/bold]       Abrir o seletor de modelos GGUF / nuvem\n"
        "  [bold]Ctrl+B[/bold]       Abrir ou fechar o painel lateral (RAM, RAG, conversas)\n"
        "  [bold]Ctrl+N[/bold]       Nova conversa no SQLite\n"
        "  [bold]Ctrl+L[/bold]       Limpar as mensagens da tela\n"
        "  [bold]Esc[/bold]          Interromper a geração atual ou fechar um menu\n"
        "  [bold]Ctrl+Q[/bold]       Sair do Tico\n"
        "\n"
        "[bold #58a6ff]Comandos e contexto no composer[/bold #58a6ff]\n"
        "  [bold]@arquivo[/bold]         Busca fuzzy e anexa arquivos do projeto\n"
        "  [bold]/model \\[id][/bold]      Abre o seletor ou carrega um modelo específico\n"
        "  [bold]/mode <modo>[/bold]     Define `local`, `auto` ou `cloud_free`\n"
        "  [bold]/rag add <path>[/bold]  Indexa arquivo ou pasta no SQLite FTS5 (BM25)\n"
        "  [bold]/stop[/bold]            Encerra o llama-server local e libera RAM/VRAM"
    ),
    "tui.provider.available": "disponível",
    "tui.provider.configured": "configurado",
    "tui.provider.no_key": "sem chave",
    "tui.bind.models": "Modelos",
    "tui.bind.panel": "Painel",
    "tui.bind.new_chat": "Nova conversa",
    "tui.bind.clear": "Limpar",
    "tui.bind.help": "Ajuda",
    "tui.bind.stop": "Parar",
    "tui.bind.quit": "Sair",
    "tui.sb.hardware": "HARDWARE E MOTOR",
    "tui.sb.loading": "Carregando...",
    "tui.sb.stop_engine": "Parar motor local",
    "tui.sb.rag": "RAG LOCAL (SQLITE FTS5)",
    "tui.sb.docs_count": "0 documentos",
    "tui.sb.toggle_rag": "Alternar RAG",
    "tui.sb.conversations": "CONVERSAS",
    "tui.sb.new_conversation": "+ Nova conversa",
    "tui.sb.untitled": "Conversa",
    "tui.hero.hints": (
        "Digite uma pergunta, use `@arquivo` para anexar código do projeto, "
        "ou `/` para comandos.\n"
        "Atalhos: Tab modo - Ctrl+M modelos - Ctrl+B painel lateral - "
        "Shift+Enter nova linha - Esc interromper"
    ),
    "tui.notice.target_set": "Alvo definido para {model_id}",
    "tui.notice.load_failed": "Falha ao carregar {model_id}: {detail}",
    "tui.notice.downloading": "Baixando {model_id}: {pct}% · {done} de {total} GB",
    "tui.notice.downloading_unsized": "Baixando {model_id}: {done} GB ate agora",
    "tui.notice.local_ready": "Modelo local {model_id} pronto ({rss} MB RSS)",
    "tui.notice.start_failed": "Não foi possível iniciar {model_id}: {error}",
    "tui.notice.new_chat": "Nova conversa iniciada",
    "tui.notice.conv_not_found": "Conversa não encontrada",
    "tui.notice.conv_load_failed": "Não foi possível carregar a conversa: {error}",
    "tui.notice.stop_failed": "Não foi possível parar o motor local: {error}",
    "tui.notice.busy": "Aguarde ou pressione Esc para interromper a resposta atual",
    "tui.notice.daemon_silent": "O daemon não responde",
    "tui.notice.hw_line": "{cpu} ({backend}) - RAM livre {ram}G - Local: {runtime}",
    "tui.notice.mode_usage": "Use /mode local, /mode auto ou /mode cloud_free",
    "tui.notice.mode_set": "Modo definido para {mode}",
    "tui.notice.no_docs": "Nenhum documento indexado (use /rag add <caminho>)",
    "tui.notice.rag_docs": "Documentos RAG: {names}",
    "tui.notice.indexing": "Indexando {path}...",
    "tui.notice.index_failed": "Falha ao indexar: {error}",
    "tui.notice.rag_error": "Erro no RAG: {error}",
    "tui.notice.unknown_command": "Comando desconhecido `{cmd}` - digite /help ou F1",
    "tui.notice.pick_conversation": "Escolha uma conversa no painel lateral (Ctrl+B fecha)",
    "tui.error.generation_failed": "**Não foi possível gerar a resposta:** `{error}`",
    "tui.tools.approval_title": "Permitir ferramenta?",
    "tui.tools.approval_body": "O modelo quer executar `{tool}` ({access}).",
    "tui.tools.reason": "Motivo: {reason}",
    "tui.tools.approval_footer": "y = permitir    n = negar",
    "tui.tools.allow": "permitir",
    "tui.tools.deny": "negar",
    "tui.tools.step_ran": "> 🔧 usou `{tool}` · {access}\n\n",
    "tui.tools.step_denied": "> ⛔ negada `{tool}` · {access}\n\n",
    "tui.error.connection": "**Erro de conexão com o daemon:** `{error}`",
    "chat.starting_daemon": "Iniciando o daemon local em {host}:{port}...",
    "chat.banner": "[strong]Tico[/strong] [muted]v{version} {mode} /help para comandos[/muted]",
    "chat.header_mode": "roteamento: {mode}",
    "chat.header_model": "local: {model}",
    "chat.header_help": "/help para comandos",
    "chat.daemon_unavailable": "Daemon indisponível",
    "chat.connect_failed": "Falha ao conectar em {url}: {error}",
    "chat.http_error": "Erro HTTP {status}",
    "chat.check_doctor": "Rode `tico doctor` ou configure chaves com `tico keys`.",
    "chat.connect_failed_plain": "Não foi possível conectar em {url}: {error}",
    "chat.generation_failed": "Falha na geração (HTTP {status})",
    "chat.current_mode": "Modo atual: {mode}",
    "chat.requested_model": "Modelo solicitado: {model}",
    "chat.load_local_hint": "Rode `/model` para carregar um GGUF local, ou `/mode local`.",
    "chat.connection_lost": "Conexão perdida com o daemon",
    "chat.mode_usage_arg": "/mode [local|auto|cloud_free]",
    "chat.commands": "Comandos",
    "chat.ram_line": "{free} GB livre / {total} GB (limite seguro {safe} GB)",
    "chat.local_engine": "Motor local",
    "chat.mode_target": "Modo / alvo",
    "chat.mode_now": (
        "Modo atual: [accent.bold]{mode}[/accent.bold] "
        "[muted](use `/mode local`, `/mode auto` ou `/mode cloud_free`)[/muted]"
    ),
    "chat.invalid_mode": "Modo inválido",
    "chat.value_unknown": "Valor '{value}' não reconhecido.",
    "chat.mode_usage": "Use `/mode local`, `/mode auto` ou `/mode cloud_free`.",
    "chat.mode_changed": "Modo alterado para {mode}",
    "chat.catalog_error": "Não foi possível ler o catálogo",
    "chat.models": "Modelos",
    "chat.model_back_to_auto": "A seleção de modelo voltou para `auto`",
    "chat.model_load_failed": "Não foi possível carregar o modelo",
    "chat.valid_ids_hint": "Veja os ids válidos com `/model`.",
    "chat.model_active": "Modelo {model} ativo ({rss} MB RSS)",
    "chat.model_start_error": "Não foi possível iniciar o modelo local",
    "chat.stop_error": "Não foi possível parar o motor local",
    "chat.engine_stopped": "Motor local encerrado; RAM/VRAM liberadas.",
    "chat.rag_on": "RAG local ativado nesta sessão.",
    "chat.rag_off": "RAG local desativado nesta sessão.",
    "chat.docs_error": "Não foi possível listar os documentos",
    "chat.no_docs": "[muted]Nenhum documento indexado. Use `/rag add <caminho>`.[/muted]",
    "chat.index_failed": "Não foi possível indexar",
    "chat.rag_error": "Erro no RAG",
    "chat.conv_create_error": "Não foi possível criar a conversa",
    "chat.history_error": "Não foi possível ler o histórico",
    "chat.unexpected_response": "Resposta inesperada do daemon",
    "chat.doctor_hint": "Rode `tico doctor` para checar o daemon.",
    "chat.no_conversations": "[muted]Nenhuma conversa salva ainda.[/muted]",
    "chat.load_hint": "/load <número> retoma uma conversa",
    "chat.conv_not_found": "Conversa não encontrada",
    "chat.conv_resumed": "Conversa retomada ({count} mensagens)",
    "chat.conv_load_error": "Não foi possível carregar a conversa",
    "chat.unknown_command": "Comando desconhecido: `{cmd}`",
    "chat.help_hint": "Digite `/help` para ver as opções",
    "chat.help.status": "RAM/VRAM, motor local e provedores",
    "chat.help.mode": "Troca o roteamento: local | auto | cloud_free",
    "chat.help.new": "Inicia uma nova conversa",
    "chat.help.load": "Retoma uma conversa pelo número",
    "chat.help.stop": "Encerra o motor local e libera RAM",
    "chat.no_prompt": "Nenhum prompt informado",
    "chat.stdin_empty": "A entrada padrão (stdin) estava vazia em modo não interativo.",
    "chat.daemon_offline": "Daemon do Tico offline",
    "chat.autostart_failed": "Não foi possível conectar nem iniciar um daemon em {url}.",
    "chat.port_hint": "Verifique se a porta 8000 está livre, ou informe `--url`.",
    "chat.serve_hint": "Execute `tico serve` em outro terminal para inspecionar os logs.",
    "chat.exit_hint": "\n[muted]Dica: digite `/sair` ou pressione Ctrl+D para sair.[/muted]",
    "chat.interrupted": "interrompido",
    "rag.no_documents": (
        "[muted]Nenhum documento indexado. Use `tico rag add <caminho>`.[/muted]"
    ),
    "ui.how_to_fix": "Como resolver:",
    "ui.warning": "Aviso:",
    "setup.service_help": "Registra o início automático ao fim do setup (ou --no-service).",
    "setup.service_prompt": "Iniciar o Tico automaticamente quando você entrar na sessão?",
}

CATALOGS: Final[dict[Locale, dict[str, str]]] = {"en": EN, "pt-BR": PT_BR}

_messages: dict[str, str] = CATALOGS[active_locale()]


def set_locale(value: Locale) -> None:
    """Switch the active locale and its catalog together."""
    global _messages
    _set_core_locale(value)
    _messages = CATALOGS[value]


def t(key: str, **kwargs: Any) -> str:
    """Look up a message, formatting it with ``kwargs`` when it has placeholders.

    Raises:
        KeyError: the key is absent, which is a bug rather than a user error -
            failing loudly keeps a typo from shipping as a blank label.
    """
    try:
        text = _messages[key]
    except KeyError:
        text = EN[key]
    return text.format(**kwargs) if kwargs else text
