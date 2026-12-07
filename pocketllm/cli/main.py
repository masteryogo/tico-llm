"""PocketLLM CLI built on the `beautiful-cli-design` contract."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import typer
import uvicorn
from rich.table import Table
from rich.text import Text

from pocketllm import __version__
from pocketllm.cli.chat_ui import run_chat_command
from pocketllm.cli.theme import (
    EXIT_INTERRUPTED,
    EXIT_NOT_FOUND,
    EXIT_RUNTIME,
    EXIT_UNAVAILABLE,
    EXIT_USAGE,
    CLIContext,
    ColorMode,
    HonestDownloadProgress,
    Trimmed,
    cursor_guard,
)
from pocketllm.core.catalog import CATALOG, get_model, plan_for_model, recommend_model
from pocketllm.core.config import RoutingMode, load_settings, save_persisted_config
from pocketllm.core.hardware import detect_hardware
from pocketllm.core.local_runtime import (
    ensure_llama_server,
    ensure_model_downloaded,
    find_llama_server_binary,
    is_model_downloaded,
)
from pocketllm.core.rag import LocalRAGEngine
from pocketllm.core.server import create_app
from pocketllm.core.storage import PocketStorage

app = typer.Typer(
    name="pocketllm",
    help="PocketLLM: IA local leve (4GB+ RAM), roteador hibrido gratuito e RAG em SQLite.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    add_completion=False,
)
rag_app = typer.Typer(
    help="Gerencia documentos locais (SQLite FTS5 BM25 + embeddings opcionais).",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
app.add_typer(rag_app, name="rag")


def _get_ctx(
    typer_ctx: typer.Context,
    *,
    json_output: bool = False,
) -> CLIContext:
    obj = typer_ctx.obj or {}
    return CLIContext(
        color=obj.get("color", "auto"),
        json_output=json_output,
        verbose=obj.get("verbose", False),
    )


def _emit_json(payload: Any) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()


@app.callback()
def main_callback(
    ctx: typer.Context,
    color: ColorMode = typer.Option(
        "auto",
        "--color",
        help="Controle de cores ANSI: auto (respeita NO_COLOR/TTY), always ou never.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Exibe logs detalhados e tracebacks completos.",
    ),
) -> None:
    """Opcoes globais de terminal e acessibilidade."""
    ctx.obj = {"color": color, "verbose": verbose}


@app.command()
def version(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help="Saida estruturada em JSON."),
) -> None:
    """Mostra a versao do PocketLLM."""
    ui = _get_ctx(ctx, json_output=json_out)
    if json_out:
        _emit_json({"name": "pocketllm", "version": __version__})
        return
    if not ui.stdout_tty:
        ui.out.print(f"pocketllm {__version__}")
        return

    # Tico greets here rather than in the chat header: standing alone with room
    # around him he reads as a character, where three rows squeezed next to text
    # in a terminal font just fuse into a smudge.
    art = Text("\n".join(ui.mascot("excited")), style="accent")
    info = Text.from_markup(
        f"[accent.bold]pocketllm[/accent.bold] [strong]{__version__}[/strong]\n"
        f"[muted]IA local primeiro, nuvem gratuita no fallback[/muted]"
    )
    grid = Table.grid(padding=(0, 3))
    grid.add_column(no_wrap=True)
    grid.add_column(vertical="middle")
    grid.add_row(art, info)
    ui.out.print()
    ui.out.print(Trimmed(grid))
    ui.out.print()


@app.command()
def doctor(
    ctx: typer.Context,
    coding: bool = typer.Option(
        False, "--coding", help="Priorizar modelo especializado em codigo."
    ),
    json_out: bool = typer.Option(False, "--json", help="Saida estruturada em JSON."),
) -> None:
    """Inspeciona hardware, recomenda o maior LLM seguro sem swap e verifica provedores."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    hw = detect_hardware()
    rec = recommend_model(hw, prefer_coding=coding or settings.prefer_coding)
    llama_bin = find_llama_server_binary(settings)
    model_cached = is_model_downloaded(settings, rec.model)

    if json_out:
        _emit_json(
            {
                "hardware": hw.model_dump(),
                "recommended": rec.model_dump(),
                "llama_server_installed": bool(llama_bin),
                "llama_server_path": str(llama_bin) if llama_bin else None,
                "recommended_model_downloaded": model_cached,
                "config": settings.to_public_dict(),
            }
        )
        return

    gpu_summary = (
        ", ".join(f"{g.name} ({g.vram_total_gb:.1f} GB {g.backend})" for g in hw.gpus)
        if hw.gpus
        else f"{ui.sym.idle} Nenhuma GPU dedicada (modo CPU)"
    )
    bin_badge = (
        ui.status_badge("ok", str(llama_bin))
        if llama_bin
        else ui.status_badge("warn", "Nao instalado (rode `pocketllm setup`)")
    )
    avx_label = (
        f"AVX2={'sim' if hw.has_avx2 else 'nao'}, AVX512={'sim' if hw.has_avx512 else 'nao'}"
    )

    ui.kv_panel(
        "Hardware & Runtime",
        [
            ("Sistema", f"{hw.os_name} ({hw.arch})"),
            (
                "CPU",
                f"{hw.cpu_brand} ({hw.cpu_cores_physical}C/{hw.cpu_cores_logical}T, {avx_label})",
            ),
            (
                "RAM",
                f"{hw.ram_available_gb:.2f} GB livre / {hw.ram_total_gb:.2f} GB total "
                f"(orcamento anti-swap: [ok]{hw.safe_ram_budget_gb:.2f} GB[/ok])",
            ),
            ("GPU", gpu_summary),
            ("Backend / Tier", f"[accent.bold]{hw.best_backend}[/accent.bold] / {hw.tier}"),
            ("llama-server", bin_badge),
        ],
    )

    offload_desc = (
        "GPU total"
        if rec.n_gpu_layers >= 999
        else (f"{rec.n_gpu_layers} camadas GPU" if rec.n_gpu_layers > 0 else "CPU")
    )
    dl_badge = (
        ui.status_badge("ok", "Baixado localmente")
        if model_cached
        else ui.status_badge("warn", f"Pendente (`pocketllm setup {rec.model.id}`)")
    )

    ui.kv_panel(
        "Recomendacao Anti-Swap",
        [
            ("Modelo", f"[ok.bold]{rec.model.id}[/ok.bold] ({rec.model.display_name})"),
            (
                "Contexto / KV",
                f"{rec.ctx_size} tokens {ui.sym.bullet} KV {rec.cache_type_k}/{rec.cache_type_v} "
                f"(~{rec.estimated_kv_gb:.2f} GB)",
            ),
            ("Execucao", f"{offload_desc} {ui.sym.bullet} {rec.threads} threads CPU"),
            (
                "Memoria est.",
                f"{rec.estimated_total_gb:.2f} GB total "
                f"(RAM ~{rec.estimated_ram_gb:.2f} GB, VRAM ~{rec.estimated_vram_gb:.2f} GB)",
            ),
            ("Status GGUF", dl_badge),
        ],
        border="ok",
    )

    providers_line = "  ".join(
        [
            ui.status_badge("ok" if settings.groq_api_key else "idle", "Groq"),
            ui.status_badge("ok" if settings.gemini_api_key else "idle", "Gemini"),
            ui.status_badge("ok" if settings.openrouter_api_key else "idle", "OpenRouter"),
        ]
    )
    ui.kv_panel(
        "Roteador Hibrido",
        [
            ("Modo padrao", f"[accent.bold]{settings.routing_mode}[/accent.bold]"),
            ("Cloud Free", providers_line),
        ],
        border="muted",
    )


@app.command()
def catalog(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help="Saida estruturada em JSON."),
) -> None:
    """Lista modelos GGUF do catalogo e indica quais cabem sem swap nesta maquina."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    hw = detect_hardware()
    rec = recommend_model(hw, prefer_coding=settings.prefer_coding)

    if json_out:
        items = [
            {
                "model": spec.model_dump(),
                "plan": plan_for_model(spec, hw).model_dump(),
                "downloaded": is_model_downloaded(settings, spec),
                "recommended": spec.id == rec.model.id,
            }
            for spec in CATALOG
        ]
        _emit_json({"recommended_id": rec.model.id, "items": items})
        return

    if not ui.stdout_tty:
        for spec in CATALOG:
            plan = plan_for_model(spec, hw)
            fits = "SAFE" if plan.fits_safely else "SWAP_RISK"
            dl = "DOWNLOADED" if is_model_downloaded(settings, spec) else "REMOTE"
            rec_tag = " [RECOMMENDED]" if spec.id == rec.model.id else ""
            ui.out.print(
                f"{spec.id}\t{spec.size_gb:.2f}GB\t{fits}\tctx={plan.ctx_size}\t{dl}{rec_tag}",
                markup=False,
            )
        return

    ui.section("Catalogo PocketLLM")
    ui.hint(
        f"tier {hw.tier} {ui.sym.bullet} limite anti-swap "
        f"{hw.safe_ram_budget_gb:.2f} GB",
        indent=0,
    )
    headers = [("modelo", "left"), ("tam.", "right"), ("memoria", "left")]
    if ui.tier != "narrow":
        headers += [("ctx / kv", "left"), ("offload", "left")]
    headers.append(("disco", "left"))
    table = ui.light_table(headers)

    for spec in CATALOG:
        plan = plan_for_model(spec, hw)
        fits = (
            ui.status_badge("ok", "Seguro") if plan.fits_safely else ui.status_badge("warn", "Swap")
        )
        offload = (
            "GPU total"
            if plan.n_gpu_layers >= 999
            else (f"{plan.n_gpu_layers}L GPU" if plan.n_gpu_layers > 0 else "CPU")
        )
        downloaded = (
            ui.status_badge("ok", "Baixado")
            if is_model_downloaded(settings, spec)
            else f"[muted]{ui.sym.idle} -[/muted]"
        )
        is_rec = spec.id == rec.model.id
        mark = f"[ok]{ui.sym.active}[/ok] " if is_rec else "  "
        label = f"{mark}[accent]{spec.id}[/accent]"

        if ui.tier == "narrow":
            table.add_row(label, f"{spec.size_gb:.2f}G", fits, downloaded)
        else:
            table.add_row(
                label,
                f"{spec.size_gb:.2f} GB",
                fits,
                f"{plan.ctx_size} {plan.cache_type_k}",
                offload,
                downloaded,
            )

    ui.out.print(table)
    ui.hint(
        f"{ui.sym.active} recomendado para este hardware ({rec.model.id})",
        indent=0,
    )
    ui.out.print()


@app.command()
def setup(
    ctx: typer.Context,
    model_arg: str | None = typer.Argument(
        None, help="ID opcional do modelo GGUF (padrao: recomendado automaticamente)."
    ),
    model: str | None = typer.Option(
        None, "--model", "-m", help="ID do modelo GGUF (padrao: recomendado automaticamente)."
    ),
    with_embeddings: bool = typer.Option(
        False, "--with-embeddings", help="Tambem baixa o modelo leve de embeddings (~150 MB)."
    ),
) -> None:
    """Baixa o binario nativo llama-server e o modelo GGUF ideal para sua maquina."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    hw = detect_hardware()

    chosen_model = model or model_arg
    if chosen_model:
        spec = get_model(chosen_model)
        if spec is None:
            ui.render_error(
                "Modelo Nao Encontrado",
                f"O ID '{chosen_model}' nao existe no catalogo.",
                fix="Execute `pocketllm catalog` para ver os IDs disponiveis.",
            )
            raise typer.Exit(EXIT_USAGE)
        plan = plan_for_model(spec, hw)
    else:
        plan = recommend_model(hw, prefer_coding=settings.prefer_coding)
        spec = plan.model

    with cursor_guard(ui):
        ui.step_open("pocketllm setup")
        ui.step_info(
            "Hardware detectado",
            f"{hw.cpu_brand} ({hw.best_backend}, RAM segura {hw.safe_ram_budget_gb:.1f} GB)\n"
            f"Alvo: {spec.id} ({spec.size_gb:.2f} GB, ctx={plan.ctx_size}, "
            f"KV={plan.cache_type_k}/{plan.cache_type_v})",
        )
        if not plan.fits_safely:
            ui.render_warning(
                f"{spec.id} ({plan.estimated_total_gb:.1f} GB) excede a margem anti-swap "
                f"({hw.safe_ram_budget_gb:.1f} GB).",
                fix="Considere um modelo menor em `pocketllm catalog`",
            )

        async def _run() -> None:
            with HonestDownloadProgress(ui) as prog:
                t_bin, cb_bin = prog.run_task(f"Runtime nativo llama-server ({hw.best_backend})")
                bin_path = await ensure_llama_server(settings, hw, on_progress=cb_bin)
                prog.mark_done(t_bin, f"llama-server pronto ({bin_path.name})")

                t_mod, cb_mod = prog.run_task(f"Modelo {spec.id} ({spec.size_gb:.2f} GB)")
                mod_path = await ensure_model_downloaded(settings, spec, on_progress=cb_mod)
                prog.mark_done(t_mod, f"Modelo pronto ({mod_path.name})")

                if with_embeddings:
                    emb_spec = get_model("nomic-embed-text-v1.5-q8")
                    if emb_spec:
                        t_emb, cb_emb = prog.run_task("Embeddings locais (150 MB)")
                        await ensure_model_downloaded(settings, emb_spec, on_progress=cb_emb)
                        save_persisted_config(settings, {"enable_embeddings": True})
                        prog.mark_done(t_emb, "Embeddings prontos (nomic-embed-text-v1.5)")

        try:
            asyncio.run(_run())
        except KeyboardInterrupt:
            ui.render_warning("Setup interrompido. O progresso parcial (.part) foi preservado.")
            raise typer.Exit(EXIT_INTERRUPTED) from None
        except Exception as exc:
            if ui.verbose:
                raise
            ui.render_error(
                "Falha no Download de Setup",
                str(exc),
                details=[f"Destino: {settings.data_dir}"],
                fix=(
                    "Verifique sua conexao e rode `pocketllm setup` "
                    "novamente (retoma de onde parou)."
                ),
            )
            raise typer.Exit(EXIT_UNAVAILABLE) from None

        if not settings.default_local_model:
            save_persisted_config(settings, {"default_local_model": spec.id})

        ui.step_done(
            "Ambiente local pronto para uso!",
            next_steps=[
                "pocketllm chat",
                "pocketllm rag add .\\meus-arquivos",
            ],
        )


@app.command()
def pull(
    ctx: typer.Context,
    model_id: str = typer.Argument(..., help="ID do modelo no catalogo."),
) -> None:
    """Baixa um modelo GGUF especifico do catalogo (com retomada automatica)."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    spec = get_model(model_id)
    if spec is None:
        ui.render_error(
            "Modelo Desconhecido",
            f"O modelo '{model_id}' nao consta no catalogo.",
            fix="Liste os modelos validos com `pocketllm catalog`.",
        )
        raise typer.Exit(EXIT_USAGE)

    async def _run() -> Path:
        with HonestDownloadProgress(ui) as prog:
            task_id, cb = prog.run_task(f"Baixando {spec.id} ({spec.size_gb:.2f} GB)")
            path = await ensure_model_downloaded(settings, spec, on_progress=cb)
            prog.mark_done(task_id, f"Modelo disponivel: {path.name}")
            return path

    with cursor_guard(ui):
        try:
            asyncio.run(_run())
        except KeyboardInterrupt:
            ui.render_warning("Download pausado. Rode o comando novamente para retomar.")
            raise typer.Exit(EXIT_INTERRUPTED) from None
        except Exception as exc:
            if ui.verbose:
                raise
            ui.render_error(
                "Falha ao Baixar Modelo",
                str(exc),
                fix=f"Tente novamente: `pocketllm pull {model_id}`",
            )
            raise typer.Exit(EXIT_UNAVAILABLE) from None


@app.command()
def mode(
    ctx: typer.Context,
    routing_mode: RoutingMode = typer.Argument(..., help="Modo: auto, local ou cloud_free."),
) -> None:
    """Altera o modo padrao do roteador hibrido."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    save_persisted_config(settings, {"routing_mode": routing_mode})
    ui.out.print(ui.status_badge("ok", f"Modo padrao alterado para `{routing_mode}`"))


@app.command()
def keys(
    ctx: typer.Context,
    groq: str | None = typer.Option(None, "--groq", help="API key gratuita da Groq."),
    gemini: str | None = typer.Option(None, "--gemini", help="API key gratuita do Google Gemini."),
    openrouter: str | None = typer.Option(
        None, "--openrouter", help="API key gratuita do OpenRouter."
    ),
) -> None:
    """Salva chaves de API Cloud Free em ~/.pocketllm/config.json."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    updates: dict[str, str | None] = {}
    if groq is not None:
        updates["groq_api_key"] = groq or None
    if gemini is not None:
        updates["gemini_api_key"] = gemini or None
    if openrouter is not None:
        updates["openrouter_api_key"] = openrouter or None
    if not updates:
        ui.render_error(
            "Nenhuma Chave Informada",
            "Passe pelo menos uma opcao de provedor.",
            fix='Exemplo: `pocketllm keys --groq "gsk_..."`',
        )
        raise typer.Exit(EXIT_USAGE)

    updated = save_persisted_config(settings, updates)
    ui.out.print(ui.status_badge("ok", f"Chaves salvas com seguranca em {updated.config_path}"))


@app.command()
def serve(
    ctx: typer.Context,
    host: str = typer.Option("127.0.0.1", "--host", help="Host de bind do daemon."),
    port: int = typer.Option(8000, "--port", "-p", help="Porta HTTP OpenAI-compatible."),
    routing_mode: RoutingMode | None = typer.Option(
        None, "--mode", help="Sobrescreve modo de roteamento (auto|local|cloud_free)."
    ),
) -> None:
    """Inicia o daemon local FastAPI (OpenAI-compatible em http://localhost:8000)."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    settings.host = host
    settings.port = port
    if routing_mode:
        settings.routing_mode = routing_mode

    if ui.stdout_tty:
        ui.kv_panel(
            f"PocketLLM Daemon v{__version__}",
            [
                ("Endpoint OpenAI", f"[accent.bold]http://{host}:{port}/v1[/accent.bold]"),
                ("Swagger Docs", f"http://{host}:{port}/docs"),
                ("Modo ativo", f"[ok.bold]{settings.routing_mode}[/ok.bold]"),
                ("Dados locais", str(settings.data_dir)),
            ],
            border="ok",
        )
        ui.out.print("[muted]Pressione Ctrl+C para encerrar o servidor.[/muted]")
    else:
        ui.log_line(
            "daemon",
            f"listening on http://{host}:{port}/v1 (mode={settings.routing_mode})",
        )

    fastapi_app = create_app(settings=settings)
    uvicorn.run(
        fastapi_app,
        host=host,
        port=port,
        log_level="info" if ui.verbose else "warning",
    )


@app.command()
def chat(
    ctx: typer.Context,
    prompt: str | None = typer.Argument(None, help="Prompt unico (omita para chat interativo)."),
    url: str = typer.Option("http://127.0.0.1:8000", "--url", help="URL do daemon PocketLLM."),
    model: str = typer.Option("auto", "--model", "-m", help="Modelo (auto ou ID especifico)."),
    routing_mode: RoutingMode | None = typer.Option(
        None, "--mode", help="Modo para esta conversa (auto|local|cloud_free)."
    ),
    use_rag: bool = typer.Option(False, "--rag", help="Consultar documentos locais indexados."),
    no_autostart: bool = typer.Option(
        False, "--no-autostart", help="Nao iniciar o daemon automaticamente se estiver parado."
    ),
    json_out: bool = typer.Option(
        False, "--json", help="Retorna JSON estruturado (apenas com prompt unico)."
    ),
) -> None:
    """Abre sessao de chat interativa (Rich Live Markdown) ou responde um prompt via pipe/CLI."""
    ui = _get_ctx(ctx, json_output=json_out)
    if json_out and prompt is None and sys.stdin.isatty():
        ui.render_error(
            "Uso Invalido de --json",
            "O modo `--json` requer um prompt unico (argumento ou stdin via pipe).",
            fix='Exemplo: `pocketllm chat "Sua pergunta" --json`',
        )
        raise typer.Exit(EXIT_USAGE)

    code = run_chat_command(
        ctx=ui,
        prompt=prompt,
        url=url,
        model=model,
        routing_mode=routing_mode,
        use_rag=use_rag,
        auto_start_daemon=not no_autostart,
    )
    if code != 0:
        raise typer.Exit(code)


@rag_app.command("add")
def rag_add(
    ctx: typer.Context,
    path: Path = typer.Argument(..., help="Arquivo ou pasta para indexar no RAG local."),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive"),
) -> None:
    """Indexa um arquivo ou pasta no SQLite FTS5 (BM25) local."""
    ui = _get_ctx(ctx)
    target = path.expanduser().resolve()
    if not target.exists():
        ui.render_error(
            "Caminho Nao Encontrado",
            f"Nao foi possivel localizar: {target}",
            fix="Verifique o caminho informado e tente novamente.",
        )
        raise typer.Exit(EXIT_NOT_FOUND)

    settings = load_settings()
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)

    async def _run() -> None:
        if target.is_dir():
            results = await rag.ingest_directory(target, recursive=recursive)
            ui.out.print(
                ui.status_badge("ok", f"{len(results)} arquivo(s) processado(s) em {target}")
            )
        else:
            res = await rag.ingest_file(target)
            detail = (
                "sem alteracoes" if res.skipped_unchanged else f"{res.document.chunk_count} trechos"
            )
            ui.out.print(ui.status_badge("ok", f"Indexado: {res.document.title} ({detail})"))

    try:
        asyncio.run(_run())
    except Exception as exc:
        if ui.verbose:
            raise
        ui.render_error(
            "Erro ao Indexar Documento",
            str(exc),
            fix="Formatos suportados: .md, .txt, codigo-fonte e .pdf (com `pocketllm[docs]`).",
        )
        raise typer.Exit(EXIT_RUNTIME) from None


@rag_app.command("list")
def rag_list(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help="Saida estruturada em JSON."),
) -> None:
    """Lista os documentos indexados no RAG local."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    storage = PocketStorage(settings.db_path)
    docs = storage.list_documents()

    if json_out:
        _emit_json([d.model_dump() for d in docs])
        return

    if not docs:
        ui.out.print("[muted]Nenhum documento indexado. Use `pocketllm rag add <caminho>`.[/muted]")
        return

    if not ui.stdout_tty:
        for d in docs:
            ui.out.print(f"{d.id}\t{d.title}\t{d.chunk_count}\t{d.source}")
        return

    ui.section("Documentos indexados")
    headers = [("id", "left"), ("titulo", "left"), ("trechos", "right")]
    if ui.tier != "narrow":
        headers.append(("origem", "left"))
    table = ui.light_table(headers)

    for d in docs:
        if ui.tier == "narrow":
            table.add_row(f"[accent]{d.id}[/accent]", d.title, str(d.chunk_count))
        else:
            table.add_row(
                f"[accent]{d.id}[/accent]",
                d.title,
                str(d.chunk_count),
                f"[muted]{d.source}[/muted]",
            )
    ui.out.print(table)
    ui.out.print()


@rag_app.command("search")
def rag_search(
    ctx: typer.Context,
    query: str = typer.Argument(..., help="Consulta para testar a busca local."),
    top_k: int = typer.Option(5, "--top-k", "-k"),
    json_out: bool = typer.Option(False, "--json", help="Saida estruturada em JSON."),
) -> None:
    """Testa a busca BM25/hibrida nos documentos indexados."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)

    hits = asyncio.run(rag.retrieve(query, top_k=top_k))
    if json_out:
        _emit_json([h.model_dump() for h in hits])
        return

    if not hits:
        ui.render_warning(
            f"Nenhum trecho encontrado para '{query}'.",
            fix="Indexe documentos antes com `pocketllm rag add <caminho>`",
        )
        return

    if not ui.stdout_tty:
        for hit in hits:
            snippet = hit.content[:200].replace("\n", " ")
            ui.out.print(
                f"[{hit.title} #{hit.chunk_index + 1} score={hit.score}] {snippet}",
                markup=False,
            )
        return

    ui.section(f"{len(hits)} trecho(s) para '{query}'")
    ui.out.print()
    for idx, hit in enumerate(hits, start=1):
        preview = hit.content[:320].replace(chr(10), " ")
        body = Text.from_markup(
            f"[strong]{hit.title}[/strong] "
            f"[muted](trecho {hit.chunk_index + 1})[/muted]"
        )
        body.append(chr(10) + preview)
        ui.out.print(ui.flow_block(body, marker=f"#{idx}", marker_style="accent"))
        ui.meta_line([hit.method, f"score={hit.score}"], indent=4)
        ui.out.print()


if __name__ == "__main__":
    app()
