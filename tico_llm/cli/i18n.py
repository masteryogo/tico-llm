"""Locale-aware message catalog for the Tico CLI.

Mirrors the desktop app's ``src/i18n.ts``: one dictionary per locale, keyed by
dotted names, resolved once at import so Typer's option and command help -
which are evaluated at decoration time - come out in the right language.

English is the default; Brazilian Portuguese is selected automatically from the
environment, and ``TICO_LANG`` overrides the detection either way.
"""

from __future__ import annotations

import locale as _locale
import os
from typing import Any, Final, Literal

Locale = Literal["en", "pt-BR"]

LANG_ENV_VAR: Final = "TICO_LANG"
DEFAULT_LOCALE: Final[Locale] = "en"


def _normalize(raw: str | None) -> Locale | None:
    """Map an environment or system locale string onto a supported locale."""
    if not raw:
        return None
    tag = raw.strip().replace("_", "-").lower()
    if tag.startswith("pt"):
        return "pt-BR"
    if tag.startswith("en"):
        return "en"
    return None


def detect_locale() -> Locale:
    """Resolve the CLI language from TICO_LANG, then the system locale."""
    explicit = _normalize(os.environ.get(LANG_ENV_VAR))
    if explicit:
        return explicit
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        found = _normalize(os.environ.get(var))
        if found:
            return found
    try:
        system, _ = _locale.getlocale()
    except (ValueError, TypeError):  # pragma: no cover - platform dependent
        system = None
    return _normalize(system) or DEFAULT_LOCALE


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
    "serve.endpoint_label": "OpenAI endpoint",
    "serve.docs_label": "Swagger docs",
    "serve.mode_label": "Active mode",
    "serve.data_label": "Local data",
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
}

PT_BR: Final[dict[str, str]] = {
    "app.help": (
        "Tico: IA local leve (4GB+ RAM), roteador hibrido gratuito e RAG em SQLite."
    ),
    "app.global_options": "Opcoes globais de terminal e acessibilidade.",
    "app.color_help": "Controle de cores ANSI: auto (respeita NO_COLOR/TTY), always ou never.",
    "app.json_help": "Saida estruturada em JSON.",
    "version.help": "Mostra a versao do Tico.",
    "doctor.help": (
        "Inspeciona hardware, recomenda o maior LLM seguro sem swap e verifica provedores."
    ),
    "doctor.prefer_coding_help": "Priorizar modelo especializado em codigo.",
    "doctor.not_installed": "Nao instalado (rode `tico setup`)",
    "doctor.verbose_help": "Exibe logs detalhados e tracebacks completos.",
    "doctor.no_gpu": "{mark} Nenhuma GPU dedicada (modo CPU)",
    "doctor.panel_hardware": "Hardware & Runtime",
    "doctor.row_system": "Sistema",
    "doctor.row_cpu": "CPU",
    "doctor.row_ram": "RAM",
    "doctor.ram_value": (
        "{free} GB livre / {total} GB total (orcamento anti-swap: [ok]{safe} GB[/ok])"
    ),
    "doctor.row_gpu": "GPU",
    "doctor.row_backend": "Backend / Tier",
    "doctor.avx": "AVX2={avx2}, AVX512={avx512}",
    "doctor.yes": "sim",
    "doctor.no": "nao",
    "doctor.offload_full_gpu": "GPU total",
    "doctor.offload_layers": "{n} camadas GPU",
    "doctor.offload_cpu": "CPU",
    "doctor.downloaded": "Baixado localmente",
    "doctor.pending": "Pendente (`tico setup {model_id}`)",
    "doctor.panel_recommendation": "Recomendacao Anti-Swap",
    "doctor.row_model": "Modelo",
    "doctor.row_context": "Contexto / KV",
    "doctor.context_value": "{ctx} tokens {bullet} KV {k}/{v} (~{kv_gb} GB)",
    "doctor.row_execution": "Execucao",
    "doctor.execution_value": "{offload} {bullet} {threads} threads CPU",
    "doctor.row_memory": "Memoria est.",
    "doctor.memory_value": "{total} GB total (RAM ~{ram} GB, VRAM ~{vram} GB)",
    "doctor.row_gguf": "Status GGUF",
    "doctor.panel_router": "Roteador Hibrido",
    "doctor.row_default_mode": "Modo padrao",
    "doctor.row_cloud_free": "Cloud Free",
    "catalog.help": (
        "Lista modelos GGUF do catalogo e indica quais cabem sem swap nesta maquina."
    ),
    "catalog.recommended_for": " recomendado para este hardware (",
    "catalog.safe": "Seguro",
    "catalog.swap": "Swap",
    "catalog.downloaded": "Baixado",
    "catalog.offload_layers_short": "{n}L GPU",
    "setup.next_rag": "tico rag add ./meus-arquivos",
    "rag.col_id": "id",
    "rag.col_title": "titulo",
    "rag.col_chunks": "trechos",
    "rag.col_source": "fonte",
    "catalog.section": "Catalogo Tico",
    "catalog.limit_hint": "tier {tier} {bullet} limite anti-swap {safe} GB",
    "catalog.col_model": "modelo",
    "catalog.col_size": "tam.",
    "catalog.col_memory": "memoria",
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
    "pull.available": "Modelo disponivel: {path}",
    "pull.retry_fix": "Tente novamente: `tico pull {model_id}`",
    "mode.arg_help": "Modo: auto, local ou cloud_free.",
    "keys.none_title": "Nenhuma Chave Informada",
    "keys.example": 'Exemplo: `tico keys --groq "gsk_..."`',
    "serve.panel_title": "Tico Daemon v{version}",
    "serve.log_listening": "listening on http://{host}:{port}/v1 (mode={mode})",
    "serve.log_token": "token Bearer exigido; leia em {path} ou defina {env_var}",
    "rag.section_documents": "Documentos indexados",
    "setup.help": "Baixa o binario nativo llama-server e o modelo GGUF ideal para sua maquina.",
    "setup.model_arg_help": "ID opcional do modelo GGUF (padrao: recomendado automaticamente).",
    "setup.model_opt_help": "ID do modelo GGUF (padrao: recomendado automaticamente).",
    "setup.embeddings_help": "Tambem baixa o modelo leve de embeddings (~150 MB).",
    "setup.allow_unverified_help": (
        "Aceita download sem checksum conferido. Use apenas se souber o risco."
    ),
    "setup.model_not_found_title": "Modelo Nao Encontrado",
    "setup.model_not_found_body": "' nao existe no catalogo.",
    "setup.model_not_found_fix": "Execute `tico catalog` para ver os IDs disponiveis.",
    "setup.too_large_fix": "Considere um modelo menor em `tico catalog`",
    "setup.download_failed_title": "Falha no Download de Setup",
    "setup.download_failed_fix": (
        "Verifique sua conexao e rode `tico setup` novamente (retoma de onde parou)."
    ),
    "setup.ready": "Ambiente local pronto para uso!",
    "setup.target_dir": "Destino: ",
    "pull.help": "Baixa um modelo GGUF especifico do catalogo (com retomada automatica).",
    "pull.model_arg_help": "ID do modelo no catalogo.",
    "pull.not_in_catalog": "' nao consta no catalogo.",
    "pull.list_valid": "Liste os modelos validos com `tico catalog`.",
    "pull.paused": "Download pausado. Rode o comando novamente para retomar.",
    "pull.failed_title": "Falha ao Baixar Modelo",
    "mode.help": "Altera o modo padrao do roteador hibrido.",
    "mode.changed": "Modo padrao alterado para `",
    "keys.help": "Salva chaves de API Cloud Free em ~/.tico/config.json.",
    "keys.groq_help": "API key gratuita da Groq.",
    "keys.gemini_help": "API key gratuita do Google Gemini.",
    "keys.openrouter_help": "API key gratuita do OpenRouter.",
    "keys.need_one": "Passe pelo menos uma opcao de provedor.",
    "keys.saved": "Chaves salvas com seguranca em ",
    "serve.help": "Inicia o daemon local FastAPI (OpenAI-compatible em http://localhost:8000).",
    "serve.host_help": "Host de bind do daemon.",
    "serve.port_help": "Porta HTTP OpenAI-compatible.",
    "serve.mode_help": "Sobrescreve modo de roteamento (auto|local|cloud_free).",
    "serve.auth_help": "Exige token Bearer. Obrigatorio (e padrao) fora de 127.0.0.1.",
    "serve.exposed_title": "Bind Exposto Sem Autenticacao",
    "serve.exposed_fix": "Use `--host 127.0.0.1` ou remova `--no-auth`.",
    "serve.auth_label": "Autenticacao",
    "serve.auth_required": "[ok.bold]token Bearer exigido[/ok.bold]",
    "serve.auth_waived": "[muted]dispensada (bind em loopback)[/muted]",
    "serve.reachable_warning": "Daemon acessivel fora desta maquina em ",
    "serve.clients_need_token": "Clientes precisam enviar `Authorization: Bearer <token>`.",
    "serve.token_at": "Token em ",
    "serve.untrusted_network": (
        "[muted]O daemon le arquivos locais e inicia processos. "
        "Exponha apenas em rede confiavel.[/muted]"
    ),
    "serve.stop_hint": "[muted]Pressione Ctrl+C para encerrar o servidor.[/muted]",
    "serve.endpoint_label": "Endpoint OpenAI",
    "serve.docs_label": "Swagger Docs",
    "serve.mode_label": "Modo ativo",
    "serve.data_label": "Dados locais",
    "chat.help": "Abre a TUI interativa ou responde um prompt unico via pipe/CLI.",
    "chat.prompt_arg_help": "Prompt unico (omita para chat interativo).",
    "chat.url_help": "URL do daemon Tico.",
    "chat.model_help": "Modelo (auto ou ID especifico).",
    "chat.mode_help": "Modo para esta conversa (auto|local|cloud_free).",
    "chat.rag_help": "Consultar documentos locais indexados.",
    "chat.no_autostart_help": "Nao iniciar o daemon automaticamente se estiver parado.",
    "chat.inline_help": "Usar modo REPL linear no scroll do terminal em vez da TUI.",
    "chat.json_help": "Retorna JSON estruturado (apenas com prompt unico).",
    "chat.json_misuse_title": "Uso Invalido de --json",
    "chat.json_misuse_body": (
        "O modo `--json` requer um prompt unico (argumento ou stdin via pipe)."
    ),
    "chat.json_misuse_fix": 'Exemplo: `tico chat "Sua pergunta" --json`',
    "rag.add_help": "Indexa um arquivo ou pasta no RAG local (SQLite FTS5).",
    "rag.path_arg_help": "Arquivo ou pasta para indexar no RAG local.",
    "rag.path_not_found_title": "Caminho Nao Encontrado",
    "rag.path_not_found_body": "Nao foi possivel localizar: ",
    "rag.files_processed": " arquivo(s) processado(s) em ",
    "rag.no_changes": "sem alteracoes",
    "rag.ingest_failed_title": "Erro ao Indexar Documento",
    "rag.supported_formats": (
        "Formatos suportados: .md, .txt, codigo-fonte e .pdf (com `tico\\[docs]`)."
    ),
    "catalog.recommended_mark": "{mark} recomendado para este hardware ({model_id})",
    "setup.model_not_found_detail": "O ID '{model_id}' nao existe no catalogo.",
    "setup.target": "Destino: {path}",
    "pull.unknown_title": "Modelo Desconhecido",
    "pull.unknown_detail": "O modelo '{model_id}' nao consta no catalogo.",
    "mode.changed_to": "Modo padrao alterado para `{mode}`",
    "keys.saved_at": "Chaves salvas com seguranca em {path}",
    "serve.reachable_at": (
        "Daemon acessivel fora desta maquina em http://{host}:{port}. "
        "Clientes precisam enviar `Authorization: Bearer <token>`."
    ),
    "serve.token_hint": "Token em {path} (ou defina {env_var}).",
    "rag.list_help": "Lista os documentos indexados no RAG local.",
    "rag.search_help": "Busca no indice local e mostra os trechos ranqueados.",
    "rag.group_help": (
        "Gerencia documentos locais (SQLite FTS5 BM25 + embeddings opcionais)."
    ),
    "rag.locate_failed": "Nao foi possivel localizar: {path}",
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
}

CATALOGS: Final[dict[Locale, dict[str, str]]] = {"en": EN, "pt-BR": PT_BR}

_active: Locale = detect_locale()
_messages: dict[str, str] = CATALOGS[_active]


def active_locale() -> Locale:
    return _active


def set_locale(value: Locale) -> None:
    """Switch the active locale. Mainly for tests and ``--lang``."""
    global _active, _messages
    _active = value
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
