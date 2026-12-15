"""Tico CLI built on the `beautiful-cli-design` contract."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import typer
import uvicorn
from rich.table import Table
from rich.text import Text

from tico_llm import __version__
from tico_llm.cli.chat_ui import run_chat_command
from tico_llm.cli.i18n import t
from tico_llm.cli.theme import (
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
from tico_llm.core.auth import (
    TOKEN_ENV_VAR,
    is_loopback_host,
    load_or_create_token,
    read_token,
    require_auth_for_host,
)
from tico_llm.core.catalog import CATALOG, get_model, plan_for_model, recommend_model
from tico_llm.core.config import RoutingMode, load_settings, save_persisted_config
from tico_llm.core.hardware import detect_hardware
from tico_llm.core.local_runtime import (
    ensure_llama_server,
    ensure_model_downloaded,
    find_llama_server_binary,
    is_model_downloaded,
)
from tico_llm.core.rag import LocalRAGEngine
from tico_llm.core.server import API_VERSION, create_app
from tico_llm.core.service import (
    UnsupportedPlatformError,
    build_plan,
    query_status,
)
from tico_llm.core.service import (
    install as install_service,
)
from tico_llm.core.service import (
    uninstall as uninstall_service,
)
from tico_llm.core.storage import PocketStorage
from tico_llm.core.takeover import claim_port, stop_daemon
from tico_llm.tools.devdocs import (
    download_db_json,
    fetch_db_json,
    index_docset,
    load_db_json,
)
from tico_llm.tools.native import build_native_provider
from tico_llm.tools.policy import classify, parse_fs_roots
from tico_llm.tools.registry import build_registry

#: Where the daemon listens unless --url says otherwise. Shared so that
#: bare `tico` and `tico chat` cannot drift apart.
DEFAULT_DAEMON_URL = "http://127.0.0.1:8000"

app = typer.Typer(
    name="tico",
    help=t("app.help"),
    # Bare `tico` opens the chat instead of printing help, the way
    # `claude`, `codex` and `agy` behave. Help stays on `tico --help`.
    no_args_is_help=False,
    pretty_exceptions_enable=False,
    add_completion=False,
)
rag_app = typer.Typer(
    help=t("rag.group_help"),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
app.add_typer(rag_app, name="rag")

service_app = typer.Typer(
    help=t("service.group_help"),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
app.add_typer(service_app, name="service")

tools_app = typer.Typer(
    help=t("tools.group_help"),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
app.add_typer(tools_app, name="tools")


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


def _version_flag(value: bool) -> None:
    """Answer ``--version`` before Click parses anything else.

    An eager option runs during parsing, so this fires before the callback
    reaches `run_chat_command` - `tico --version` must print and exit, never
    boot a daemon. The flag duplicates the `version` command on purpose:
    every other CLI on the machine accepts it, and without it Click answered
    "No such option: --version (Possible options: --verbose)".
    """
    if not value:
        return
    sys.stdout.write("tico " + __version__ + chr(10))
    raise typer.Exit()


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    version_flag: bool = typer.Option(
        False,
        "--version",
        "-V",
        help=t("version.flag_help"),
        is_eager=True,
        callback=lambda value: _version_flag(value),
    ),
    color: ColorMode = typer.Option(
        "auto",
        "--color",
        help=t("app.color_help"),
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help=t("doctor.verbose_help"),
    ),
) -> None:
    """Global terminal and accessibility options; bare `tico` opens the chat."""
    ctx.obj = {"color": color, "verbose": verbose}
    if ctx.invoked_subcommand is not None:
        return

    # The defaults are repeated from `chat` rather than invoked through Click:
    # that command's defaults are typer.Option objects, so ctx.invoke would
    # hand the function OptionInfo instances instead of values.
    code = run_chat_command(
        ctx=_get_ctx(ctx),
        prompt=None,
        url=DEFAULT_DAEMON_URL,
        model="auto",
        routing_mode=None,
        use_rag=False,
        auto_start_daemon=True,
        inline_mode=False,
    )
    if code != 0:
        raise typer.Exit(code)


@app.command(help=t("version.help"))
def version(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """Show the Tico version."""
    ui = _get_ctx(ctx, json_output=json_out)
    if json_out:
        _emit_json({"name": "tico", "version": __version__})
        return
    if not ui.stdout_tty:
        ui.out.print(f"tico {__version__}")
        return

    # Tico greets here rather than in the chat header: standing alone with room
    # around him he reads as a character, where three rows squeezed next to text
    # in a terminal font just fuse into a smudge.
    art = Text("\n".join(ui.mascot("excited")), style="accent")
    info = Text.from_markup(
        f"[accent.bold]tico[/accent.bold] [strong]{__version__}[/strong]\n"
        f"[muted]{t('version.tagline')}[/muted]"
    )
    grid = Table.grid(padding=(0, 3))
    grid.add_column(no_wrap=True)
    grid.add_column(vertical="middle")
    grid.add_row(art, info)
    ui.out.print()
    ui.out.print(Trimmed(grid))
    ui.out.print()


@app.command(help=t("doctor.help"))
def doctor(
    ctx: typer.Context,
    coding: bool = typer.Option(
        False, "--coding", help=t("doctor.prefer_coding_help")
    ),
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """Inspect hardware, recommend the largest swap-safe LLM, and check providers."""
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
        else t("doctor.no_gpu", mark=ui.sym.idle)
    )
    bin_badge = (
        ui.status_badge("ok", str(llama_bin))
        if llama_bin
        else ui.status_badge("warn", t("doctor.not_installed"))
    )
    yes, no = t("doctor.yes"), t("doctor.no")
    avx_label = t(
        "doctor.avx",
        avx2=yes if hw.has_avx2 else no,
        avx512=yes if hw.has_avx512 else no,
    )

    ui.kv_panel(
        t("doctor.panel_hardware"),
        [
            (t("doctor.row_system"), f"{hw.os_name} ({hw.arch})"),
            (
                t("doctor.row_cpu"),
                f"{hw.cpu_brand} ({hw.cpu_cores_physical}C/{hw.cpu_cores_logical}T, {avx_label})",
            ),
            (
                t("doctor.row_ram"),
                t(
                    "doctor.ram_value",
                    free=f"{hw.ram_available_gb:.2f}",
                    total=f"{hw.ram_total_gb:.2f}",
                    safe=f"{hw.safe_ram_budget_gb:.2f}",
                ),
            ),
            (t("doctor.row_gpu"), gpu_summary),
            (
                t("doctor.row_backend"),
                f"[accent.bold]{hw.best_backend}[/accent.bold] / {hw.tier}",
            ),
            ("llama-server", bin_badge),
        ],
    )

    offload_desc = (
        t("doctor.offload_full_gpu")
        if rec.n_gpu_layers >= 999
        else (
            t("doctor.offload_layers", n=rec.n_gpu_layers)
            if rec.n_gpu_layers > 0
            else t("doctor.offload_cpu")
        )
    )
    dl_badge = (
        ui.status_badge("ok", t("doctor.downloaded"))
        if model_cached
        else ui.status_badge("warn", t("doctor.pending", model_id=rec.model.id))
    )

    ui.kv_panel(
        t("doctor.panel_recommendation"),
        [
            (
                t("doctor.row_model"),
                f"[ok.bold]{rec.model.id}[/ok.bold] ({rec.model.display_name})",
            ),
            (
                t("doctor.row_context"),
                t(
                    "doctor.context_value",
                    ctx=rec.ctx_size,
                    bullet=ui.sym.bullet,
                    k=rec.cache_type_k,
                    v=rec.cache_type_v,
                    kv_gb=f"{rec.estimated_kv_gb:.2f}",
                ),
            ),
            (
                t("doctor.row_execution"),
                t(
                    "doctor.execution_value",
                    offload=offload_desc,
                    bullet=ui.sym.bullet,
                    threads=rec.threads,
                ),
            ),
            (
                t("doctor.row_memory"),
                t(
                    "doctor.memory_value",
                    total=f"{rec.estimated_total_gb:.2f}",
                    ram=f"{rec.estimated_ram_gb:.2f}",
                    vram=f"{rec.estimated_vram_gb:.2f}",
                ),
            ),
            (t("doctor.row_gguf"), dl_badge),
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
        t("doctor.panel_router"),
        [
            (
                t("doctor.row_default_mode"),
                f"[accent.bold]{settings.routing_mode}[/accent.bold]",
            ),
            (t("doctor.row_cloud_free"), providers_line),
        ],
        border="muted",
    )


@app.command(help=t("catalog.help"))
def catalog(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """List catalog GGUF models and show which fit without swapping on this machine."""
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

    ui.section(t("catalog.section"))
    ui.hint(
        t(
            "catalog.limit_hint",
            tier=hw.tier,
            bullet=ui.sym.bullet,
            safe=f"{hw.safe_ram_budget_gb:.2f}",
        ),
        indent=0,
    )
    headers = [
        (t("catalog.col_model"), "left"),
        (t("catalog.col_size"), "right"),
        (t("catalog.col_memory"), "left"),
    ]
    if ui.tier != "narrow":
        headers += [(t("catalog.col_ctx"), "left"), (t("catalog.col_offload"), "left")]
    headers.append((t("catalog.col_disk"), "left"))
    table = ui.light_table(headers)

    for spec in CATALOG:
        plan = plan_for_model(spec, hw)
        fits = (
            ui.status_badge("ok", t("catalog.safe"))
            if plan.fits_safely
            else ui.status_badge("warn", t("catalog.swap"))
        )
        offload = (
            t("doctor.offload_full_gpu")
            if plan.n_gpu_layers >= 999
            else (
                t("catalog.offload_layers_short", n=plan.n_gpu_layers)
                if plan.n_gpu_layers > 0
                else t("doctor.offload_cpu")
            )
        )
        downloaded = (
            ui.status_badge("ok", t("catalog.downloaded"))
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
        t("catalog.recommended_mark", mark=ui.sym.active, model_id=rec.model.id),
        indent=0,
    )
    ui.out.print()



def _maybe_enable_autostart(ui: CLIContext, choice: bool | None) -> bool:
    """Offer autostart at the end of `tico setup`.

    ``choice`` is None when the user said nothing: ask, but only on a real
    terminal. A non-interactive run (CI, a script, a pipe) must never block on
    a prompt, so silence there means "do not install".
    """
    if choice is False:
        return False
    if choice is None:
        if not ui.stdout_tty:
            return False
        if not typer.confirm(t("setup.service_prompt"), default=True):
            return False

    try:
        plan = build_plan(load_settings())
    except UnsupportedPlatformError:
        ui.render_warning(t("service.unsupported_fix"))
        return False

    failed = next((r for r in install_service(plan) if not r.ok), None)
    if failed is not None:
        ui.render_warning(
            t("service.install_failed_title"),
            fix=t("service.install_failed_fix"),
        )
        return False
    if plan.platform == "windows":
        ui.render_warning(t("service.windows_no_restart_note"))
    ui.log_line("service", t("service.installed"))
    return True


@app.command(help=t("setup.help"))
def setup(
    ctx: typer.Context,
    model_arg: str | None = typer.Argument(
        None, help=t("setup.model_arg_help")
    ),
    model: str | None = typer.Option(
        None, "--model", "-m", help=t("setup.model_opt_help")
    ),
    with_embeddings: bool = typer.Option(
        False, "--with-embeddings", help=t("setup.embeddings_help")
    ),
    allow_unverified: bool = typer.Option(
        False,
        "--allow-unverified",
        help=t("setup.allow_unverified_help"),
    ),
    service: bool | None = typer.Option(
        None,
        "--service/--no-service",
        help=t("setup.service_help"),
    ),
) -> None:
    """Download the native llama-server binary and the best GGUF for your machine."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    hw = detect_hardware()

    chosen_model = model or model_arg
    if chosen_model:
        spec = get_model(chosen_model)
        if spec is None:
            ui.render_error(
                t("setup.model_not_found_title"),
                t("setup.model_not_found_detail", model_id=chosen_model),
                fix=t("setup.model_not_found_fix"),
            )
            raise typer.Exit(EXIT_USAGE)
        plan = plan_for_model(spec, hw)
    else:
        plan = recommend_model(hw, prefer_coding=settings.prefer_coding)
        spec = plan.model

    with cursor_guard(ui):
        ui.step_open(t("setup.step_title"))
        ui.step_info(
            t("setup.hw_detected"),
            t(
                "setup.hw_summary",
                cpu=hw.cpu_brand,
                backend=hw.best_backend,
                safe=f"{hw.safe_ram_budget_gb:.1f}",
                model_id=spec.id,
                size=f"{spec.size_gb:.2f}",
                ctx=plan.ctx_size,
                k=plan.cache_type_k,
                v=plan.cache_type_v,
            ),
        )
        if not plan.fits_safely:
            ui.render_warning(
                t(
                    "setup.exceeds_budget",
                    model_id=spec.id,
                    needed=f"{plan.estimated_total_gb:.1f}",
                    safe=f"{hw.safe_ram_budget_gb:.1f}",
                ),
                fix=t("setup.too_large_fix"),
            )

        async def _run() -> None:
            with HonestDownloadProgress(ui) as prog:
                t_bin, cb_bin = prog.run_task(
                    t("setup.task_runtime", backend=hw.best_backend)
                )
                bin_path = await ensure_llama_server(
                    settings, hw, on_progress=cb_bin, allow_unverified=allow_unverified
                )
                prog.mark_done(t_bin, t("setup.runtime_ready", name=bin_path.name))

                t_mod, cb_mod = prog.run_task(
                    t("setup.task_model", model_id=spec.id, size=f"{spec.size_gb:.2f}")
                )
                mod_path = await ensure_model_downloaded(
                    settings, spec, on_progress=cb_mod, allow_unverified=allow_unverified
                )
                prog.mark_done(t_mod, t("setup.model_ready", name=mod_path.name))

                if with_embeddings:
                    emb_spec = get_model("nomic-embed-text-v1.5-q8")
                    if emb_spec:
                        t_emb, cb_emb = prog.run_task(t("setup.task_embeddings"))
                        await ensure_model_downloaded(
                            settings,
                            emb_spec,
                            on_progress=cb_emb,
                            allow_unverified=allow_unverified,
                        )
                        save_persisted_config(settings, {"enable_embeddings": True})
                        prog.mark_done(t_emb, t("setup.embeddings_ready"))

        try:
            asyncio.run(_run())
        except KeyboardInterrupt:
            ui.render_warning(t("setup.interrupted"))
            raise typer.Exit(EXIT_INTERRUPTED) from None
        except Exception as exc:
            if ui.verbose:
                raise
            ui.render_error(
                t("setup.download_failed_title"),
                str(exc),
                details=[t("setup.target", path=settings.data_dir)],
                fix=t("setup.download_failed_fix"),
            )
            raise typer.Exit(EXIT_UNAVAILABLE) from None

        if not settings.default_local_model:
            save_persisted_config(settings, {"default_local_model": spec.id})

        autostart = _maybe_enable_autostart(ui, service)

        next_steps = ["tico chat", t("setup.next_rag")]
        if not autostart:
            next_steps.append("tico service install")
        ui.step_done(t("setup.ready"), next_steps=next_steps)


@app.command(help=t("pull.help"))
def pull(
    ctx: typer.Context,
    model_id: str = typer.Argument(..., help=t("pull.model_arg_help")),
    allow_unverified: bool = typer.Option(
        False,
        "--allow-unverified",
        help=t("setup.allow_unverified_help"),
    ),
) -> None:
    """Download a specific catalog GGUF model (resumes automatically)."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    spec = get_model(model_id)
    if spec is None:
        ui.render_error(
            t("pull.unknown_title"),
            t("pull.unknown_detail", model_id=model_id),
            fix=t("pull.list_valid"),
        )
        raise typer.Exit(EXIT_USAGE)

    async def _run() -> Path:
        with HonestDownloadProgress(ui) as prog:
            task_id, cb = prog.run_task(
                t("pull.downloading", model_id=spec.id, size=f"{spec.size_gb:.2f}")
            )
            path = await ensure_model_downloaded(
                settings, spec, on_progress=cb, allow_unverified=allow_unverified
            )
            prog.mark_done(task_id, t("pull.available", path=path.name))
            return path

    with cursor_guard(ui):
        try:
            asyncio.run(_run())
        except KeyboardInterrupt:
            ui.render_warning(t("pull.paused"))
            raise typer.Exit(EXIT_INTERRUPTED) from None
        except Exception as exc:
            if ui.verbose:
                raise
            ui.render_error(
                t("pull.failed_title"),
                str(exc),
                fix=t("pull.retry_fix", model_id=model_id),
            )
            raise typer.Exit(EXIT_UNAVAILABLE) from None


@app.command(help=t("mode.help"))
def mode(
    ctx: typer.Context,
    routing_mode: RoutingMode = typer.Argument(..., help=t("mode.arg_help")),
) -> None:
    """Change the default mode of the hybrid router."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    save_persisted_config(settings, {"routing_mode": routing_mode})
    ui.out.print(ui.status_badge("ok", t("mode.changed_to", mode=routing_mode)))


@app.command(help=t("keys.help"))
def keys(
    ctx: typer.Context,
    groq: str | None = typer.Option(None, "--groq", help=t("keys.groq_help")),
    gemini: str | None = typer.Option(None, "--gemini", help=t("keys.gemini_help")),
    openrouter: str | None = typer.Option(
        None, "--openrouter", help=t("keys.openrouter_help")
    ),
) -> None:
    """Store free Cloud API keys in ~/.tico/config.json."""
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
            t("keys.none_title"),
            t("keys.need_one"),
            fix=t("keys.example"),
        )
        raise typer.Exit(EXIT_USAGE)

    updated = save_persisted_config(settings, updates)
    ui.out.print(ui.status_badge("ok", t("keys.saved_at", path=updated.config_path)))


@app.command(help=t("serve.help"))
def serve(
    ctx: typer.Context,
    host: str = typer.Option("127.0.0.1", "--host", help=t("serve.host_help")),
    port: int = typer.Option(8000, "--port", "-p", help=t("serve.port_help")),
    routing_mode: RoutingMode | None = typer.Option(
        None, "--mode", help=t("serve.mode_help")
    ),
    auth: bool | None = typer.Option(
        None,
        "--auth/--no-auth",
        help=t("serve.auth_help"),
    ),
) -> None:
    """Start the local FastAPI daemon (OpenAI-compatible at http://localhost:8000)."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    settings.host = host
    settings.port = port
    if routing_mode:
        settings.routing_mode = routing_mode

    try:
        settings.require_auth = require_auth_for_host(host, auth)
    except ValueError as exc:
        ui.render_error(
            t("serve.exposed_title"),
            str(exc),
            fix=t("serve.exposed_fix"),
        )
        raise typer.Exit(EXIT_USAGE) from exc

    token: str | None = None
    if settings.require_auth:
        token = load_or_create_token(settings)

    # Claim the port before building the app. A daemon from an older build
    # answering here is the worst case for a client: it looks healthy and
    # drops every setting it does not recognise, so it is replaced rather
    # than left to serve a contract nobody else speaks.
    claim = claim_port(settings, host, port, token=token)
    if claim.outcome == "occupied_foreign":
        ui.render_error(
            t("serve.port_busy_title", port=port),
            t("serve.port_busy_body", port=port),
            fix=t("serve.port_busy_fix"),
        )
        raise typer.Exit(EXIT_UNAVAILABLE)
    if claim.outcome == "occupied_same":
        ui.render_error(
            t("serve.already_running_title", port=port),
            t("serve.already_running_body", api=claim.probe.api_version),
            fix=t("serve.already_running_fix"),
        )
        raise typer.Exit(EXIT_UNAVAILABLE)
    if claim.outcome == "failed":
        ui.render_error(
            t("serve.takeover_failed_title", port=port),
            t("serve.takeover_failed_body", old=claim.probe.api_version, port=port),
            fix=t("serve.takeover_failed_fix", pid=claim.probe.pid or "?"),
        )
        raise typer.Exit(EXIT_UNAVAILABLE)
    if claim.outcome == "taken":
        ui.log_line(
            "daemon",
            t(
                "serve.takeover_replacing",
                port=port,
                old=claim.probe.api_version,
                new=API_VERSION,
            ),
        )
        ui.log_line("daemon", t("serve.takeover_done", pid=claim.stopped_pid or "?"))

    if ui.stdout_tty:
        ui.kv_panel(
            t("serve.panel_title", version=__version__),
            [
                (t("serve.endpoint_label"), f"[accent.bold]http://{host}:{port}/v1[/accent.bold]"),
                (t("serve.docs_label"), f"http://{host}:{port}/docs"),
                (t("serve.mode_label"), f"[ok.bold]{settings.routing_mode}[/ok.bold]"),
                (t("serve.data_label"), str(settings.data_dir)),
                (
                    t("serve.auth_label"),
                    t("serve.auth_required")
                    if settings.require_auth
                    else t("serve.auth_waived"),
                ),
            ],
            border="ok",
        )
        if settings.require_auth and token:
            ui.render_warning(
                t("serve.reachable_at", host=host, port=port),
                fix=t(
                    "serve.token_hint",
                    path=settings.data_dir / "daemon_token",
                    env_var=TOKEN_ENV_VAR,
                ),
            )
        if not is_loopback_host(host):
            ui.out.print(
                t("serve.untrusted_network")
            )
        ui.out.print(t("serve.stop_hint"))
    else:
        ui.log_line(
            "daemon",
            t("serve.log_listening", host=host, port=port, mode=settings.routing_mode),
        )
        if settings.require_auth:
            # Headless operators (systemd, Docker, CI) must learn where the token is.
            ui.log_line(
                "daemon",
                t(
                    "serve.log_token",
                    path=settings.data_dir / "daemon_token",
                    env_var=TOKEN_ENV_VAR,
                ),
            )

    fastapi_app = create_app(settings=settings)
    server = uvicorn.Server(
        uvicorn.Config(
            fastapi_app,
            host=host,
            port=port,
            log_level="info" if ui.verbose else "warning",
        )
    )
    # `POST /api/shutdown` needs a way to end the loop. Driving the Server
    # object directly -- rather than `uvicorn.run`, which hides it -- lets the
    # endpoint ask for the same graceful stop Ctrl-C triggers, so the lifespan
    # still runs and the llama-server child is reaped.
    fastapi_app.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()


@app.command(help=t("stop.help"))
def stop(
    ctx: typer.Context,
    host: str = typer.Option("127.0.0.1", "--host", help=t("serve.host_help")),
    port: int = typer.Option(8000, "--port", "-p", help=t("serve.port_help")),
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """Stop the running local Tico daemon."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    token = read_token(settings)
    result = stop_daemon(settings, host, port, token=token)

    if json_out:
        _emit_json(
            {
                "outcome": result.outcome,
                "host": host,
                "port": port,
                "stopped_pid": result.stopped_pid,
            }
        )
        if result.outcome in ("foreign", "failed"):
            raise typer.Exit(EXIT_UNAVAILABLE)
        return

    if result.outcome == "not_running":
        ui.out.print(t("stop.not_running", host=host, port=port))
        return
    if result.outcome == "foreign":
        ui.render_error(
            t("serve.port_busy_title", port=port),
            t("serve.port_busy_body", port=port),
            fix=t("serve.port_busy_fix"),
        )
        raise typer.Exit(EXIT_UNAVAILABLE)
    if result.outcome == "failed":
        pid = result.probe.pid if result.probe.pid is not None else "?"
        ui.render_error(
            t("stop.failed_title", port=port),
            t("stop.failed_body", port=port),
            fix=t("stop.failed_fix", pid=pid),
        )
        raise typer.Exit(EXIT_UNAVAILABLE)

    if result.stopped_pid is not None:
        ui.step_done(t("stop.done", pid=result.stopped_pid))
    else:
        ui.step_done(t("stop.done_no_pid"))


@app.command()
def chat(
    ctx: typer.Context,
    prompt: str | None = typer.Argument(None, help=t("chat.prompt_arg_help")),
    url: str = typer.Option(DEFAULT_DAEMON_URL, "--url", help=t("chat.url_help")),
    model: str = typer.Option("auto", "--model", "-m", help=t("chat.model_help")),
    routing_mode: RoutingMode | None = typer.Option(
        None, "--mode", help=t("chat.mode_help")
    ),
    use_rag: bool = typer.Option(False, "--rag", help=t("chat.rag_help")),
    no_autostart: bool = typer.Option(
        False, "--no-autostart", help=t("chat.no_autostart_help")
    ),
    inline: bool = typer.Option(
        False, "--inline", help=t("chat.inline_help")
    ),
    json_out: bool = typer.Option(
        False, "--json", help=t("chat.json_help")
    ),
) -> None:
    """Open the interactive TUI, or answer a single prompt via pipe/CLI."""
    ui = _get_ctx(ctx, json_output=json_out)
    if json_out and prompt is None and sys.stdin.isatty():
        ui.render_error(
            t("chat.json_misuse_title"),
            t("chat.json_misuse_body"),
            fix=t("chat.json_misuse_fix"),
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
        inline_mode=inline,
    )
    if code != 0:
        raise typer.Exit(code)


@rag_app.command("add", help=t("rag.add_help"))
def rag_add(
    ctx: typer.Context,
    path: Path = typer.Argument(..., help=t("rag.path_arg_help")),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive"),
) -> None:
    """Index a file or folder into the local SQLite FTS5 (BM25) store."""
    ui = _get_ctx(ctx)
    target = path.expanduser().resolve()
    if not target.exists():
        ui.render_error(
            t("rag.path_not_found_title"),
            t("rag.locate_failed", path=target),
            fix=t("rag.check_path_fix"),
        )
        raise typer.Exit(EXIT_NOT_FOUND)

    settings = load_settings()
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)

    async def _run() -> None:
        if target.is_dir():
            results = await rag.ingest_directory(target, recursive=recursive)
            ui.out.print(
                ui.status_badge("ok", t("rag.files_in", count=len(results), path=target))
            )
        else:
            res = await rag.ingest_file(target)
            detail = (
                t("rag.no_changes")
                if res.skipped_unchanged
                else t("rag.chunks", count=res.document.chunk_count)
            )
            ui.out.print(
                ui.status_badge(
                    "ok", t("rag.indexed", title=res.document.title, detail=detail)
                )
            )

    try:
        asyncio.run(_run())
    except Exception as exc:
        if ui.verbose:
            raise
        ui.render_error(
            t("rag.ingest_failed_title"),
            str(exc),
            fix=t("rag.supported_formats"),
        )
        raise typer.Exit(EXIT_RUNTIME) from None


@rag_app.command("list", help=t("rag.list_help"))
def rag_list(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """List the documents indexed in the local RAG."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings(create_dirs=False)
    storage = PocketStorage(settings.db_path)
    docs = storage.list_documents()

    if json_out:
        _emit_json([d.model_dump() for d in docs])
        return

    if not docs:
        ui.out.print(t("rag.no_documents"))
        return

    if not ui.stdout_tty:
        for d in docs:
            ui.out.print(f"{d.id}\t{d.title}\t{d.chunk_count}\t{d.source}")
        return

    ui.section(t("rag.section_documents"))
    headers = [
        (t("rag.col_id"), "left"),
        (t("rag.col_title"), "left"),
        (t("rag.col_chunks"), "right"),
    ]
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


@rag_app.command("search", help=t("rag.search_help"))
def rag_search(
    ctx: typer.Context,
    query: str = typer.Argument(..., help=t("rag.query_help")),
    top_k: int = typer.Option(5, "--top-k", "-k"),
    json_out: bool = typer.Option(False, "--json", help=t("app.json_help")),
) -> None:
    """Test the BM25/hybrid search over the indexed documents."""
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
            t("rag.none_for", query=query),
            fix=t("rag.index_first"),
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

    ui.section(t("rag.hits_header", count=len(hits), query=query))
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


@tools_app.command("list", help=t("tools.list_help"))
def tools_list(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """List the native + MCP tools the model can currently call."""
    ui = _get_ctx(ctx, json_output=json_out)
    settings = load_settings()
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)
    registry = build_registry(
        settings,
        extra_providers=[build_native_provider(rag, parse_fs_roots(settings.tool_fs_roots))],
    )

    async def _run() -> list[dict[str, Any]]:
        await registry.load()
        rows = [
            {
                "name": spec.name,
                "provider": spec.provider,
                "access": classify(spec),
                "description": spec.description,
            }
            for spec in registry.specs()
        ]
        await registry.aclose()
        return rows

    rows = asyncio.run(_run())

    if json_out:
        _emit_json({"tools": rows, "errors": registry.errors})
        return

    if not settings.tools_enabled:
        ui.out.print(ui.status_badge("warn", t("tools.disabled_note")))
    if not rows:
        ui.out.print(ui.status_badge("info", t("tools.none")))
    else:
        ui.section(t("tools.list_header", count=len(rows)))
        for row in rows:
            line = Text.from_markup(
                f"[strong]{row['name']}[/strong] [muted]({row['access']})[/muted]"
            )
            if row["description"]:
                line.append(chr(10) + row["description"][:160])
            ui.out.print(ui.flow_block(line, marker=row["access"][:1].upper()))
    if registry.errors:
        ui.out.print()
        ui.section(t("tools.errors_header"))
        for name, err in registry.errors.items():
            ui.out.print(ui.status_badge("error", f"{name}: {err}"))


@tools_app.command("index-docs", help=t("tools.index_help"))
def tools_index_docs(
    ctx: typer.Context,
    path: Path | None = typer.Argument(None, help=t("tools.path_arg_help")),
    slug: str = typer.Option(..., "--slug", help=t("tools.slug_help")),
    fetch: bool = typer.Option(False, "--fetch", help=t("tools.fetch_help")),
) -> None:
    """Index a DevDocs docset into the offline docs search (reuses the RAG index).

    With a path, reads a db.json already on disk. With no path, the docset is
    downloaded straight into memory and indexed - the file was never wanted for
    itself, only as a step on the way to the index.
    """
    ui = _get_ctx(ctx)
    target = path.expanduser().resolve() if path is not None else None

    if target is None:
        try:
            db = fetch_db_json(slug)
        except Exception as exc:
            if ui.verbose:
                raise
            ui.render_error(t("tools.fetch_failed", slug=slug), str(exc))
            raise typer.Exit(EXIT_RUNTIME) from None
    else:
        if fetch:
            try:
                written = download_db_json(slug, target)
            except Exception as exc:
                if ui.verbose:
                    raise
                ui.render_error(t("tools.fetch_failed", slug=slug), str(exc))
                raise typer.Exit(EXIT_RUNTIME) from None
            ui.out.print(
                ui.status_badge("ok", t("tools.fetched", bytes=written, slug=slug))
            )

        if not target.is_file():
            ui.render_error(
                t("tools.path_not_found_title"),
                t("rag.locate_failed", path=target),
                fix=t("rag.check_path_fix"),
            )
            raise typer.Exit(EXIT_NOT_FOUND)
        db = load_db_json(target)

    settings = load_settings()
    storage = PocketStorage(settings.db_path)
    rag = LocalRAGEngine(storage)

    async def _run() -> int:
        return await index_docset(rag, slug, db)

    try:
        count = asyncio.run(_run())
    except Exception as exc:
        if ui.verbose:
            raise
        ui.render_error(t("tools.path_not_found_title"), str(exc))
        raise typer.Exit(EXIT_RUNTIME) from None

    ui.out.print(ui.status_badge("ok", t("tools.indexed_docset", count=count, slug=slug)))


if __name__ == "__main__":
    app()


def _daemon_responds(settings: Any) -> bool:
    """Probe /health so status reflects reality, not just registration."""
    url = f"http://{settings.host}:{settings.port}/health"
    try:
        resp = httpx.get(url, timeout=2.0)
    except httpx.HTTPError:
        return False
    return resp.status_code == 200


def _plan_or_exit(ui: CLIContext, linger: bool = False):
    """Build the autostart plan, turning an unsupported OS into a clean exit."""
    try:
        return build_plan(load_settings(), linger=linger)
    except UnsupportedPlatformError as exc:
        ui.render_error(
            t("service.unsupported_title"),
            str(exc),
            fix=t("service.unsupported_fix"),
        )
        raise typer.Exit(EXIT_UNAVAILABLE) from None


@service_app.command("install", help=t("service.install_help"))
def service_install(
    ctx: typer.Context,
    linger: bool = typer.Option(False, "--linger", help=t("service.linger_help")),
) -> None:
    """Register the daemon to start at every sign-in."""
    ui = _get_ctx(ctx)
    plan = _plan_or_exit(ui, linger=linger)

    results = install_service(plan)
    failed = next((r for r in results if not r.ok), None)
    if failed is not None:
        ui.render_error(
            t("service.install_failed_title"),
            failed.output or " ".join(failed.argv),
            details=[" ".join(failed.argv)],
            fix=t("service.install_failed_fix"),
        )
        raise typer.Exit(EXIT_RUNTIME)

    details = [t("service.definition_at", path=plan.location)]
    if plan.note:
        details.append(t("service.logs_at", path=plan.note))
    for line in details:
        ui.log_line("service", line)
    if plan.platform == "windows":
        ui.render_warning(t("service.windows_no_restart_note"))

    ui.step_done(t("service.installed"), next_steps=[t("service.next_autostart")])


@service_app.command("uninstall", help=t("service.uninstall_help"))
def service_uninstall(ctx: typer.Context) -> None:
    """Remove the autostart entry."""
    ui = _get_ctx(ctx)
    plan = _plan_or_exit(ui)
    for result in uninstall_service(plan):
        if not result.ok and ui.verbose:
            ui.log_line("service", result.output, level="warn")
    ui.step_done(t("service.uninstalled"))


@service_app.command("status", help=t("service.status_help"))
def service_status(ctx: typer.Context) -> None:
    """Show whether autostart is registered and whether the daemon answers."""
    ui = _get_ctx(ctx)
    settings = load_settings()
    plan = _plan_or_exit(ui)
    result = query_status(plan)
    registered = result.ok
    alive = _daemon_responds(settings)

    if ui.json_output:
        _emit_json(
            {
                "platform": plan.platform,
                "registered": registered,
                "definition": str(plan.definition_path),
                "daemon_responding": alive,
                "url": f"http://{settings.host}:{settings.port}",
            }
        )
        return

    rows = [
        (
            t("service.registered", platform=plan.platform)
            if registered
            else t("service.not_registered"),
            "",
        ),
        (t("service.definition_at", path=plan.location), ""),
        (
            t("service.daemon_up", host=settings.host, port=settings.port)
            if alive
            else t("service.daemon_down", host=settings.host, port=settings.port),
            "",
        ),
    ]
    for label, _ in rows:
        ui.log_line("service", label)
    if not registered:
        raise typer.Exit(EXIT_NOT_FOUND)
