"""Local OpenAI-compatible FastAPI daemon powering CLI, SDK clients, and Tauri desktop app."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from tico_llm import __version__
from tico_llm.core.auth import (
    extract_bearer,
    is_loopback_host,
    is_rebinding_candidate,
    load_or_create_token,
    tokens_match,
)
from tico_llm.core.catalog import (
    CATALOG,
    get_model,
    plan_for_model,
    recommend_model,
)
from tico_llm.core.config import (
    MCPServerConfig,
    RoutingMode,
    TicoSettings,
    ToolPermission,
    join_fs_roots,
    load_settings,
    save_persisted_config,
)
from tico_llm.core.context import ContextBudgetManager
from tico_llm.core.daemon_record import clear_record, write_record
from tico_llm.core.devdocs_jobs import DocsetIndexer
from tico_llm.core.errors import ModelInUseError, ModelNotFoundError, describe
from tico_llm.core.fsguard import PathNotAllowedError, resolve_ingest_path
from tico_llm.core.hardware import HardwareProfile, detect_hardware
from tico_llm.core.local_runtime import (
    LocalLlamaRuntime,
    delete_local_model,
    is_model_downloaded,
    model_disk_bytes,
)
from tico_llm.core.rag import LocalRAGEngine, RetrievedChunk, augment_messages_with_rag
from tico_llm.core.reasoning import (
    ReasoningEffort,
    ThinkingStreamParser,
    apply_reasoning_to_payload,
    default_thinking_budget,
    extract_message_reasoning,
)
from tico_llm.core.router import HybridRouter
from tico_llm.core.storage import PocketStorage
from tico_llm.tools.devdocs import (
    MAX_DB_BYTES,
    fetch_docs_index,
    installed_docsets,
    remove_docset,
)
from tico_llm.tools.loop import ToolLoop
from tico_llm.tools.native import build_native_provider
from tico_llm.tools.policy import AuditLogger, ToolPolicy, parse_fs_roots
from tico_llm.tools.registry import ToolRegistry, build_registry

#: Value of ``/health``'s ``service`` field, used by clients to confirm identity.
SERVICE_NAME = "tico"

#: Contract version of the HTTP API, bumped whenever a client-visible endpoint
#: or config field is added or changed.
#:
#: The release version cannot carry this: two builds of ``0.4.0`` -- one
#: installed, one from a source tree -- can disagree about whole endpoints, and
#: a client comparing version strings sees a match and attaches to the stale
#: one. A daemon that predates this field reports no ``api_version`` at all, so
#: clients read its absence as 0 and treat it as stale.
#:
#: 1: first version to declare itself (``/health`` gains api_version and pid,
#:    ``POST /api/shutdown``, unknown config keys rejected).
API_VERSION = 1

#: Endpoints reachable without a token so clients can probe a running daemon.
PUBLIC_PATHS = frozenset({"/health"})

#: Browser origins allowed to call the daemon: the Vite dev servers and the
#: Tauri webview. Shared by the CORS layer and the shutdown guard, which must
#: agree on what counts as "our own front end".
ALLOWED_ORIGINS = (
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
)


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = "auto"
    messages: list[dict[str, Any]]
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    # Tico optional extensions
    mode: RoutingMode | None = None
    use_rag: bool = False
    rag_top_k: int = Field(default=4, ge=1, le=20)
    conversation_id: str | None = None
    # When true (and tools are enabled in config), Tico runs the agentic tool
    # loop server-side instead of a single completion.
    use_tools: bool = False
    # When true (streaming only), a write/exec tool emits an approval event and
    # waits for the client to allow or deny it, instead of denying headlessly.
    interactive: bool = False
    # Locale tag of the calling UI ('pt-BR', 'en'). Declaring it is far more
    # reliable than hoping the model infers the answer's language from a context
    # full of English tool output.
    language: str | None = None
    # Reasoning & context harness controls (optional, backwards-compatible).
    reasoning_effort: ReasoningEffort | None = None
    thinking_budget: int | None = Field(default=None, ge=0)
    auto_compact: bool | None = None


class ToolApprovalRequest(BaseModel):
    approved: bool


class LocalStartRequest(BaseModel):
    model_id: str | None = None
    auto_download: bool = True


class ConfigUpdateRequest(BaseModel):
    # Pydantic ignores unknown fields by default, and that default is what
    # made the stale-daemon bug invisible: a newer client sent `tools_enabled`
    # to an older daemon, the field was dropped without a word, and the reply
    # was a cheerful 200 carrying a config that never changed. Forbidding
    # extras turns any future mismatch into a 422 the user can see.
    model_config = ConfigDict(extra="forbid")

    routing_mode: RoutingMode | None = None
    default_local_model: str | None = None
    prefer_coding: bool | None = None
    enable_embeddings: bool | None = None
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    groq_model: str | None = None
    gemini_model: str | None = None
    openrouter_model: str | None = None
    # Tool use
    tools_enabled: bool | None = None
    mcp_servers: list[MCPServerConfig] | None = None
    tool_overrides: dict[str, ToolPermission] | None = None
    # A list is accepted as well as the stored string: `os.pathsep` differs by
    # platform, so a UI that had to join the roots itself would need to know
    # which OS the daemon runs on. It sends paths; the daemon joins them.
    tool_fs_roots: str | list[str] | None = None
    tool_max_iterations: int | None = None
    reasoning_effort: ReasoningEffort | None = None
    auto_compact_context: bool | None = None


class CreateConversationRequest(BaseModel):
    title: str = "Nova conversa"


class RenameConversationRequest(BaseModel):
    title: str


class IngestTextRequest(BaseModel):
    title: str
    source: str
    text: str


class IngestPathRequest(BaseModel):
    path: str
    recursive: bool = True


class SearchRagRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=20)


class IndexDocsetRequest(BaseModel):
    slug: str


def _http_error(status_code: int, exc: Exception) -> HTTPException:
    """Raise with the error's stable ``code``, not only its English prose.

    ``tico_llm.core.errors`` deliberately writes machine-readable English and
    leaves wording to the presentation layer, but the HTTP boundary used to
    forward ``str(exc)`` alone. The desktop app then had nothing to translate
    and printed an English sentence inside a Portuguese panel.
    """
    return HTTPException(
        status_code=status_code,
        detail={"code": getattr(exc, "code", "tico_error"), "message": describe(exc)},
    )


@dataclass
class DaemonContext:
    settings: TicoSettings
    hardware: HardwareProfile
    local_runtime: LocalLlamaRuntime
    router: HybridRouter
    storage: PocketStorage
    rag: LocalRAGEngine
    #: Lazily built on first tool-enabled request; holds live MCP subprocesses.
    tool_registry: ToolRegistry | None = None
    #: Open interactive tool approvals, keyed by id, awaited by the loop and
    #: resolved by POST /v1/tool_approvals/{id}.
    pending_approvals: dict[str, asyncio.Future[bool]] = field(default_factory=dict)
    #: Runs at most one DevDocs indexing job; its progress is polled.
    docset_indexer: DocsetIndexer = field(default_factory=DocsetIndexer)


async def _ensure_tool_registry(ctx: DaemonContext) -> ToolRegistry:
    """Build (once) and return the registry of native + configured MCP tools."""
    if ctx.tool_registry is None:
        native = build_native_provider(ctx.rag, parse_fs_roots(ctx.settings.tool_fs_roots))
        registry = build_registry(ctx.settings, extra_providers=[native])
        await registry.load()
        ctx.tool_registry = registry
    return ctx.tool_registry


def _tool_model_fn(
    ctx: DaemonContext, payload: dict[str, Any], mode: RoutingMode
) -> Any:
    """Adapt the router to the loop's ``ModelFn`` interface."""
    base_payload = {
        k: v for k, v in payload.items() if k not in {"messages", "tools", "tool_choice"}
    }

    async def model_fn(
        msgs: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        p = dict(base_payload)
        p["messages"] = msgs
        if tools:
            p["tools"] = tools
        completion = await ctx.router.complete(p, mode=mode)
        return completion.response

    return model_fn


def _build_tool_loop(
    ctx: DaemonContext,
    registry: ToolRegistry,
    language: str | None = None,
    *,
    auto_compact: bool | None = None,
) -> ToolLoop:
    """Build the headless server-side loop (no approval callback)."""
    effective_compact = (
        ctx.settings.auto_compact_context if auto_compact is None else auto_compact
    )
    return ToolLoop(
        registry,
        ToolPolicy.from_settings(ctx.settings),
        audit=AuditLogger(ctx.settings.data_dir / "tool_audit.log"),
        approval=None,
        max_iterations=ctx.settings.tool_max_iterations,
        language=language,
        ctx_size=getattr(ctx.local_runtime, "active_ctx_size", None),
        auto_compact=effective_compact,
    )


def _tool_headers(meta: dict[str, Any], mode: RoutingMode) -> dict[str, str]:
    return {
        "X-Tico-Provider": str(meta.get("provider", "")),
        "X-Tico-Model": str(meta.get("model", "")),
        "X-Tico-Mode": str(meta.get("mode", mode)),
        "X-Tico-Fallback": "true" if meta.get("fallback_used") else "false",
        "X-Tico-Tools": "true",
    }


async def _run_tool_loop(
    ctx: DaemonContext,
    registry: ToolRegistry,
    payload: dict[str, Any],
    messages: list[dict[str, Any]],
    mode: RoutingMode,
    language: str | None = None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Run the loop to completion and return (body, response headers)."""
    loop = _build_tool_loop(ctx, registry, language)
    result = await loop.run(messages, _tool_model_fn(ctx, payload, mode))

    body = dict(result.response)
    body["tico_tool_steps"] = [s.model_dump() for s in result.steps]
    return body, _tool_headers(body.get("tico") or {}, mode)


def _stream_tool_loop(
    ctx: DaemonContext,
    registry: ToolRegistry,
    payload: dict[str, Any],
    messages: list[dict[str, Any]],
    mode: RoutingMode,
    rag_sources: list[dict[str, Any]],
    conversation_id: str | None,
    language: str | None = None,
) -> StreamingResponse:
    """Stream the loop as SSE: one ``tico_tool_step`` event per call, then the answer."""
    loop = _build_tool_loop(ctx, registry, language)
    model_fn = _tool_model_fn(ctx, payload, mode)

    async def _gen() -> AsyncIterator[str]:
        try:
            async for event in loop.run_events(messages, model_fn):
                if event["type"] == "step":
                    payload_out = {"tico_tool_step": event["step"].model_dump()}
                    yield f"data: {json.dumps(payload_out, ensure_ascii=False)}\n\n"
                    continue
                if event["type"] == "compacted":
                    payload_out = {"tico_context": event["report"].model_dump()}
                    yield f"data: {json.dumps(payload_out, ensure_ascii=False)}\n\n"
                    continue
                response = event["response"]
                content = _extract_assistant_text(response)
                meta = response.get("tico") or {}
                chunk = _final_chunk(response, content, rag_sources)
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                if conversation_id and content:
                    ctx.storage.add_message(
                        conversation_id,
                        "assistant",
                        content,
                        provider=meta.get("provider"),
                        model=meta.get("model"),
                    )
        except Exception as exc:
            err = {"error": {"message": describe(exc), "type": "tool_loop"}}
            yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        _gen(), media_type="text/event-stream", headers={"X-Tico-Tools": "true"}
    )


def _final_chunk(
    response: dict[str, Any], content: str, rag_sources: list[dict[str, Any]]
) -> dict[str, Any]:
    meta = response.get("tico") or {}
    delta: dict[str, Any] = {"role": "assistant", "content": content}
    choices = response.get("choices") or []
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        if isinstance(msg.get("reasoning_content"), str) and msg["reasoning_content"]:
            delta["reasoning_content"] = msg["reasoning_content"]
    chunk: dict[str, Any] = {
        "id": response.get("id", "chatcmpl-tico"),
        "object": "chat.completion.chunk",
        "model": response.get("model"),
        "choices": [
            {
                "index": 0,
                "delta": delta,
                "finish_reason": "stop",
            }
        ],
        "tico": meta,
    }
    if rag_sources:
        chunk["rag_sources"] = rag_sources
    return chunk


def _stream_tool_loop_interactive(
    ctx: DaemonContext,
    registry: ToolRegistry,
    payload: dict[str, Any],
    messages: list[dict[str, Any]],
    mode: RoutingMode,
    rag_sources: list[dict[str, Any]],
    conversation_id: str | None,
    approval_timeout: float = 120.0,
    language: str | None = None,
) -> StreamingResponse:
    """Stream the loop with interactive approval over the ``pending_approvals`` channel.

    A write/exec verdict emits a ``tico_tool_approval`` event and blocks the loop
    until POST /v1/tool_approvals/{id} resolves it (or the timeout denies it).
    """
    model_fn = _tool_model_fn(ctx, payload, mode)
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    async def approval(spec: Any, arguments: dict[str, Any], decision: Any) -> bool:
        approval_id = uuid4().hex
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        ctx.pending_approvals[approval_id] = future
        await queue.put(
            (
                "event",
                {
                    "tico_tool_approval": {
                        "id": approval_id,
                        "tool": spec.name,
                        "access": decision.access,
                        "reason": decision.reason,
                        "arguments_keys": sorted(arguments.keys()),
                    }
                },
            )
        )
        try:
            return await asyncio.wait_for(future, timeout=approval_timeout)
        except (TimeoutError, asyncio.CancelledError):
            return False
        finally:
            ctx.pending_approvals.pop(approval_id, None)

    loop = ToolLoop(
        registry,
        ToolPolicy.from_settings(ctx.settings),
        audit=AuditLogger(ctx.settings.data_dir / "tool_audit.log"),
        approval=approval,
        max_iterations=ctx.settings.tool_max_iterations,
        language=language,
        ctx_size=getattr(ctx.local_runtime, "active_ctx_size", None),
        auto_compact=ctx.settings.auto_compact_context,
    )

    async def _drive() -> None:
        try:
            async for event in loop.run_events(messages, model_fn):
                if event["type"] == "step":
                    await queue.put(("event", {"tico_tool_step": event["step"].model_dump()}))
                elif event["type"] == "compacted":
                    await queue.put(("event", {"tico_context": event["report"].model_dump()}))
                else:
                    await queue.put(("final", event["response"]))
        except Exception as exc:  # noqa: BLE001 - surfaced to the client as an SSE error
            await queue.put(("error", exc))
        finally:
            await queue.put(("done", None))

    async def _gen() -> AsyncIterator[str]:
        task = asyncio.create_task(_drive())
        try:
            while True:
                kind, data = await queue.get()
                if kind == "event":
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                elif kind == "final":
                    content = _extract_assistant_text(data)
                    chunk = _final_chunk(data, content, rag_sources)
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    if conversation_id and content:
                        meta = data.get("tico") or {}
                        ctx.storage.add_message(
                            conversation_id, "assistant", content,
                            provider=meta.get("provider"), model=meta.get("model"),
                        )
                elif kind == "error":
                    err = {"error": {"message": describe(data), "type": "tool_loop"}}
                    yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"
                elif kind == "done":
                    break
        finally:
            task.cancel()
            # A disconnect must not leave a tool waiting: deny anything pending.
            for fut in list(ctx.pending_approvals.values()):
                if not fut.done():
                    fut.set_result(False)
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        _gen(), media_type="text/event-stream", headers={"X-Tico-Tools": "true"}
    )


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return " ".join(
                    part.get("text", "") for part in content if isinstance(part, dict)
                ).strip()
    return ""


def _extract_assistant_text(resp: dict[str, Any]) -> str:
    choices = resp.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    return content if isinstance(content, str) else ""


def create_app(
    settings: TicoSettings | None = None,
    hardware: HardwareProfile | None = None,
    local_runtime: LocalLlamaRuntime | None = None,
    router: HybridRouter | None = None,
    storage: PocketStorage | None = None,
    rag: LocalRAGEngine | None = None,
) -> FastAPI:
    """Create the Tico FastAPI daemon application."""
    cfg = settings or load_settings()
    hw = hardware or detect_hardware()
    runtime = local_runtime or LocalLlamaRuntime(cfg, hw)
    hybrid_router = router or HybridRouter(cfg, runtime)
    store = storage or PocketStorage(cfg.db_path)
    rag_engine = rag or LocalRAGEngine(store, runtime)

    ctx = DaemonContext(
        settings=cfg,
        hardware=hw,
        local_runtime=runtime,
        router=hybrid_router,
        storage=store,
        rag=rag_engine,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Written only once the server is actually up, so the record never
        # advertises a daemon that failed to bind the port.
        write_record(ctx.settings, ctx.settings.port, API_VERSION)
        try:
            yield
        finally:
            if ctx.tool_registry is not None:
                await ctx.tool_registry.aclose()
            await ctx.local_runtime.stop()
            clear_record(ctx.settings)

    app = FastAPI(
        title="Tico Local Daemon",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.ctx = ctx

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(ALLOWED_ORIGINS),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Tico-Provider",
            "X-Tico-Model",
            "X-Tico-Mode",
            "X-Tico-Fallback",
        ],
    )

    auth_required = bool(cfg.require_auth)
    auth_token = load_or_create_token(cfg) if auth_required else None
    app.state.auth_required = auth_required

    @app.middleware("http")
    async def _guard(request: Request, call_next: Any) -> Any:
        """Reject cross-origin host spoofing and, when exposed, missing tokens."""
        if request.method == "OPTIONS":
            return await call_next(request)

        # DNS-rebinding guard: a loopback daemon must only answer to loopback names.
        if is_loopback_host(cfg.host):
            hostname = (request.headers.get("host") or "").rsplit(":", 1)[0]
            if is_rebinding_candidate(hostname):
                return JSONResponse(
                    status_code=421,
                    content={"error": {"message": "Unrecognized Host header.", "type": "host"}},
                )

        if auth_required and request.url.path not in PUBLIC_PATHS:
            presented = extract_bearer(request.headers.get("authorization"))
            if not tokens_match(auth_token or "", presented):
                return JSONResponse(
                    status_code=401,
                    content={
                        "error": {
                            "message": "Missing or invalid bearer token.",
                            "type": "authentication_error",
                        }
                    },
                    headers={"WWW-Authenticate": "Bearer"},
                )

        return await call_next(request)

    # --- Health & Status ---

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            # Identifies this daemon to clients that find a listener on the
            # expected port: port 8000 is widely shared, and a client must not
            # send conversations or API keys to whatever happens to answer.
            "service": SERVICE_NAME,
            "status": "ok",
            "version": __version__,
            # What a client must read to decide whether this daemon speaks its
            # API. `version` is the human-facing release string and says
            # nothing useful here -- see API_VERSION.
            "api_version": API_VERSION,
            # Lets a client that must take this port terminate the holder when
            # the graceful shutdown endpoint cannot be reached.
            "pid": os.getpid(),
            "routing_mode": ctx.settings.routing_mode,
            "local_state": ctx.local_runtime.status().state,
            "auth_required": auth_required,
        }

    @app.post("/api/shutdown")
    async def shutdown(request: Request) -> dict[str, Any]:
        """Stop this daemon so a newer build can take the port.

        Three independent guards, because this endpoint ends the process:

        * the caller must be on loopback -- a daemon exposed to a network must
          never be stoppable from it;
        * a browser `Origin` must be one of ours. CORS alone is not enough: a
          JSON POST is preflighted and would be blocked, but a *simple* POST
          (``text/plain``) skips preflight entirely and reaches this handler,
          so any page the user visits could otherwise kill their daemon;
        * the bearer token, enforced for every non-public path by `_guard`.
        """
        client = request.client.host if request.client else ""
        if not is_loopback_host(client):
            raise HTTPException(
                status_code=403,
                detail="Shutdown is only available from this machine.",
            )
        origin = request.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            raise HTTPException(
                status_code=403,
                detail="Shutdown is not available to this origin.",
            )
        request_shutdown = getattr(app.state, "request_shutdown", None)
        if request_shutdown is None:
            # Started by something that did not hand us a way to stop (an
            # embedded test client, say). Saying so is better than pretending.
            raise HTTPException(
                status_code=501,
                detail="This daemon was not started with a shutdown hook.",
            )
        request_shutdown()
        # The body goes out before the loop winds down, so the caller learns
        # the request was accepted instead of seeing the connection drop.
        return {"status": "stopping", "pid": os.getpid()}

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        rec = recommend_model(ctx.hardware, prefer_coding=ctx.settings.prefer_coding)
        return {
            "version": __version__,
            "hardware": ctx.hardware.model_dump(),
            "recommended": rec.model_dump(),
            "local_runtime": ctx.local_runtime.status().model_dump(),
            "providers": [p.model_dump() for p in ctx.router.provider_statuses()],
            "config": ctx.settings.to_public_dict(),
            "stats": {
                "documents": len(ctx.storage.list_documents()),
                "conversations": len(ctx.storage.list_conversations(limit=500)),
            },
        }

    @app.get("/api/catalog")
    async def api_catalog() -> dict[str, Any]:
        rec = recommend_model(ctx.hardware, prefer_coding=ctx.settings.prefer_coding)
        items = []
        for spec in CATALOG:
            plan = plan_for_model(spec, ctx.hardware)
            items.append(
                {
                    "model": spec.model_dump(),
                    "plan": plan.model_dump(),
                    "downloaded": is_model_downloaded(ctx.settings, spec),
                    "disk_bytes": model_disk_bytes(ctx.settings, spec),
                    "recommended": spec.id == rec.model.id,
                }
            )
        return {"recommended_id": rec.model.id, "items": items}

    # --- OpenAI-compatible Endpoints ---

    @app.get("/v1/models")
    async def list_openai_models() -> dict[str, Any]:
        now_ts = int(time.time())
        data: list[dict[str, Any]] = [
            {
                "id": "auto",
                "object": "model",
                "created": now_ts,
                "owned_by": "tico",
            }
        ]
        for spec in CATALOG:
            if spec.role == "embedding":
                continue
            data.append(
                {
                    "id": spec.id,
                    "object": "model",
                    "created": now_ts,
                    "owned_by": "local",
                    "downloaded": is_model_downloaded(ctx.settings, spec),
                }
            )
        for p in ctx.router.cloud_providers:
            if p.configured:
                data.append(
                    {
                        "id": f"{p.name}/{p.spec.default_model}",
                        "object": "model",
                        "created": now_ts,
                        "owned_by": p.name,
                    }
                )
        return {"object": "list", "data": data}

    @app.post("/v1/chat/completions")
    async def chat_completions(
        req: ChatCompletionRequest,
        x_tico_mode: RoutingMode | None = Header(default=None),
    ) -> Any:
        effective_mode: RoutingMode = req.mode or x_tico_mode or ctx.settings.routing_mode
        user_text = _last_user_text(req.messages)

        # Decided before retrieval, because it changes what the RAG preamble
        # tells the model to do when the excerpts miss: give up, or go looking
        # with the tools.
        tools_active = bool(req.use_tools and ctx.settings.tools_enabled)

        rag_chunks: list[RetrievedChunk] = []
        messages = list(req.messages)
        if req.use_rag and user_text:
            rag_chunks = await ctx.rag.retrieve(user_text, top_k=req.rag_top_k)
            messages = augment_messages_with_rag(
                messages, rag_chunks, tools_available=tools_active
            )

        if req.conversation_id and user_text:
            ctx.storage.add_message(req.conversation_id, "user", user_text)

        payload = req.model_dump(
            exclude={
                "mode", "use_rag", "rag_top_k", "conversation_id", "use_tools",
                "interactive", "language", "reasoning_effort", "thinking_budget",
                "auto_compact",
            },
            exclude_none=True,
        )
        effective_effort: ReasoningEffort = req.reasoning_effort or ctx.settings.reasoning_effort
        effective_compact = (
            ctx.settings.auto_compact_context if req.auto_compact is None else req.auto_compact
        )
        active_ctx_size = getattr(ctx.local_runtime, "active_ctx_size", None)
        effective_budget = (
            req.thinking_budget
            if req.thinking_budget is not None
            else default_thinking_budget(effective_effort, ctx_size=active_ctx_size)
        )
        compaction_report = None
        if effective_compact and active_ctx_size and not tools_active:
            messages, compaction_report = ContextBudgetManager().compact_messages(
                messages, ctx_size=active_ctx_size
            )
        payload["messages"] = messages
        payload = apply_reasoning_to_payload(
            payload,
            effective_effort,
            thinking_budget=effective_budget,
            model_id=ctx.local_runtime.active_model_id or req.model,
        )

        # Server-side tool loop (native + MCP tools). Supports both a single
        # JSON body and an SSE stream that emits one event per tool step.
        if tools_active:
            registry = await _ensure_tool_registry(ctx)
            if registry.specs():
                rag_sources = [c.model_dump() for c in rag_chunks]
                if req.stream and req.interactive:
                    return _stream_tool_loop_interactive(
                        ctx, registry, payload, messages, effective_mode,
                        rag_sources, req.conversation_id, language=req.language,
                    )
                if req.stream:
                    return _stream_tool_loop(
                        ctx, registry, payload, messages, effective_mode,
                        rag_sources, req.conversation_id, language=req.language,
                    )
                try:
                    body, headers = await _run_tool_loop(
                        ctx, registry, payload, messages, effective_mode,
                        language=req.language,
                    )
                except Exception as exc:
                    raise _http_error(503, exc) from exc
                if rag_chunks:
                    body["rag_sources"] = rag_sources
                if req.conversation_id:
                    assistant_text = _extract_assistant_text(body)
                    if assistant_text:
                        meta = body.get("tico") or {}
                        ctx.storage.add_message(
                            req.conversation_id,
                            "assistant",
                            assistant_text,
                            provider=meta.get("provider"),
                            model=meta.get("model"),
                        )
                return JSONResponse(content=body, headers=headers)

        if req.stream:
            try:
                routed_stream = await ctx.router.stream(payload, mode=effective_mode)
            except Exception as exc:
                raise _http_error(503, exc) from exc

            rag_sources = [c.model_dump() for c in rag_chunks]

            async def _event_generator() -> AsyncIterator[str]:
                collected: list[str] = []
                first_chunk = True
                think_parser = ThinkingStreamParser(
                    budget_tokens=effective_budget if effective_budget > 0 else None
                )
                if compaction_report and compaction_report.compacted:
                    ctx_evt = {"tico_context": compaction_report.model_dump()}
                    yield f"data: {json.dumps(ctx_evt, ensure_ascii=False)}\n\n"
                async for line in routed_stream:
                    if not line.startswith("data: ") or line.startswith("data: [DONE]"):
                        for kind, piece in think_parser.flush():
                            if kind == "content" and piece:
                                collected.append(piece)
                        yield line
                        continue

                    try:
                        obj = json.loads(line[6:].strip())
                    except json.JSONDecodeError:
                        yield line
                        continue

                    if not isinstance(obj, dict):
                        yield line
                        continue

                    if first_chunk and rag_sources:
                        obj["rag_sources"] = rag_sources
                        first_chunk = False

                    choices = obj.get("choices")
                    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                        delta = choices[0].get("delta")
                        if isinstance(delta, dict):
                            raw_content = delta.get("content")
                            raw_reasoning = delta.get("reasoning_content")
                            c_delta = raw_content if isinstance(raw_content, str) else None
                            r_delta = raw_reasoning if isinstance(raw_reasoning, str) else None
                            if c_delta is not None or r_delta is not None:
                                events = think_parser.feed(
                                    content_delta=c_delta,
                                    reasoning_delta=r_delta,
                                )
                                new_delta = {
                                    k: v
                                    for k, v in delta.items()
                                    if k not in {"content", "reasoning_content"}
                                }
                                thought_text = "".join(t for k, t in events if k == "thinking")
                                visible_text = "".join(t for k, t in events if k == "content")
                                if thought_text:
                                    new_delta["reasoning_content"] = thought_text
                                if visible_text:
                                    new_delta["content"] = visible_text
                                    if req.conversation_id:
                                        collected.append(visible_text)
                                choices[0]["delta"] = new_delta
                                line = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
                    elif first_chunk and rag_sources:
                        line = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

                    yield line

                if req.conversation_id and collected:
                    ctx.storage.add_message(
                        req.conversation_id,
                        "assistant",
                        "".join(collected),
                        provider=routed_stream.meta.provider,
                        model=routed_stream.meta.model,
                        fallback_used=routed_stream.meta.fallback_used,
                        latency_ms=routed_stream.meta.latency_ms,
                    )

            return StreamingResponse(
                _event_generator(),
                media_type="text/event-stream",
                headers=routed_stream.meta.to_headers(),
            )

        try:
            result = await ctx.router.complete(payload, mode=effective_mode)
        except Exception as exc:
            raise _http_error(503, exc) from exc

        body = dict(result.response)
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            msg = choices[0].get("message")
            if isinstance(msg, dict):
                reasoning_text, visible_text = extract_message_reasoning(msg)
                if reasoning_text:
                    new_msg = dict(msg)
                    new_msg["reasoning_content"] = reasoning_text
                    new_msg["content"] = visible_text
                    body["choices"] = [dict(choices[0], message=new_msg), *choices[1:]]
        if compaction_report and compaction_report.compacted:
            body["tico_context"] = compaction_report.model_dump()
        if rag_chunks:
            body["rag_sources"] = [c.model_dump() for c in rag_chunks]

        if req.conversation_id:
            assistant_text = _extract_assistant_text(body)
            if assistant_text:
                ctx.storage.add_message(
                    req.conversation_id,
                    "assistant",
                    assistant_text,
                    provider=result.meta.provider,
                    model=result.meta.model,
                    fallback_used=result.meta.fallback_used,
                    latency_ms=result.meta.latency_ms,
                )

        return JSONResponse(content=body, headers=result.meta.to_headers())

    @app.post("/v1/tool_approvals/{approval_id}")
    async def resolve_tool_approval(
        approval_id: str, req: ToolApprovalRequest
    ) -> dict[str, Any]:
        """Resolve a pending interactive tool approval (allow or deny)."""
        future = ctx.pending_approvals.get(approval_id)
        if future is None or future.done():
            raise HTTPException(
                status_code=404, detail="Unknown or already-resolved approval."
            )
        future.set_result(req.approved)
        return {"approval_id": approval_id, "approved": req.approved}

    # --- Local Runtime Control ---

    @app.post("/api/local/start")
    async def local_start(req: LocalStartRequest) -> dict[str, Any]:
        try:
            status = await ctx.local_runtime.start(
                model_id=req.model_id,
                auto_download=req.auto_download,
            )
            return status.model_dump()
        except Exception as exc:
            raise _http_error(400, exc) from exc

    @app.post("/api/local/stop")
    async def local_stop() -> dict[str, Any]:
        await ctx.local_runtime.stop()
        return ctx.local_runtime.status().model_dump()

    @app.delete("/api/local/models/{model_id}")
    async def local_delete_model(model_id: str) -> dict[str, Any]:
        spec = get_model(model_id)
        if spec is None:
            raise _http_error(404, ModelNotFoundError(f"Unknown model {model_id!r}."))
        runtime = ctx.local_runtime
        fetching = runtime.download_progress
        loaded = runtime.status()
        in_use = (
            (loaded.model_id == spec.id and loaded.state != "stopped")
            or (fetching is not None and fetching.model_id == spec.id)
            or (spec.role == "embedding" and runtime.embed_running)
        )
        if in_use:
            raise _http_error(
                409,
                ModelInUseError(f"{spec.id} is loaded or downloading; unload it first."),
            )
        return {"model_id": spec.id, "freed_bytes": delete_local_model(ctx.settings, spec)}

    # --- Configuration ---

    @app.get("/api/config")
    async def get_config() -> dict[str, Any]:
        return ctx.settings.to_public_dict()

    @app.patch("/api/config")
    async def update_config(req: ConfigUpdateRequest) -> dict[str, Any]:
        updates = req.model_dump(exclude_none=True)
        if isinstance(updates.get("tool_fs_roots"), list):
            updates["tool_fs_roots"] = join_fs_roots(updates["tool_fs_roots"])
        # Allow clearing API keys by sending empty string
        for key in ("groq_api_key", "gemini_api_key", "openrouter_api_key"):
            if key in updates and updates[key] == "":
                updates[key] = None
        ctx.settings = save_persisted_config(ctx.settings, updates)
        ctx.local_runtime.settings = ctx.settings
        ctx.router.reload_settings(ctx.settings)
        # Tool config may have changed (servers, policy): drop the cached
        # registry so the next tool request rebuilds it from fresh settings.
        if ctx.tool_registry is not None:
            await ctx.tool_registry.aclose()
            ctx.tool_registry = None
        return ctx.settings.to_public_dict()

    @app.get("/api/tools")
    async def list_tools() -> dict[str, Any]:
        """Tools the model can use right now, for the settings screen.

        Empty while tools are off, so opening settings never starts MCP
        subprocesses for a feature the user has not enabled.
        """
        if not ctx.settings.tools_enabled:
            return {"enabled": False, "tools": [], "errors": {}, "overrides": {}}
        registry = await _ensure_tool_registry(ctx)
        policy = ToolPolicy.from_settings(ctx.settings)
        tools = []
        for s in registry.specs():
            access, permission, overridden = policy.base_permission(s)
            tools.append(
                {
                    "name": s.name,
                    "raw_name": s.raw_name,
                    "provider": s.provider,
                    "description": s.description,
                    "access": access,
                    "permission": permission,
                    "overridden": overridden,
                }
            )
        # A loaded model whose chat template declares no tools drops the tool
        # list silently and answers from memory, so the screen must be able to
        # say so rather than show a healthy list that does nothing.
        local_status = ctx.local_runtime.status()
        return {
            "enabled": True,
            "tools": tools,
            "model_supports_tools": (
                local_status.supports_tools if local_status.state == "ready" else None
            ),
            "model_id": local_status.model_id,
            "errors": dict(registry.errors),
            "overrides": dict(ctx.settings.tool_overrides),
        }

    # --- Conversations ---

    @app.get("/api/conversations")
    async def list_conversations() -> list[dict[str, Any]]:
        return [c.model_dump() for c in ctx.storage.list_conversations()]

    @app.post("/api/conversations")
    async def create_conversation(req: CreateConversationRequest) -> dict[str, Any]:
        return ctx.storage.create_conversation(title=req.title).model_dump()

    @app.get("/api/conversations/{conversation_id}/messages")
    async def get_conversation_messages(conversation_id: str) -> list[dict[str, Any]]:
        conv = ctx.storage.get_conversation(conversation_id)
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return [m.model_dump() for m in ctx.storage.get_messages(conversation_id)]

    @app.patch("/api/conversations/{conversation_id}")
    async def rename_conversation(
        conversation_id: str, req: RenameConversationRequest
    ) -> dict[str, Any]:
        if not ctx.storage.rename_conversation(conversation_id, req.title):
            raise HTTPException(status_code=404, detail="Conversation not found")
        conv = ctx.storage.get_conversation(conversation_id)
        return conv.model_dump() if conv else {"id": conversation_id, "title": req.title}

    @app.delete("/api/conversations")
    async def delete_all_conversations() -> dict[str, Any]:
        deleted = ctx.storage.delete_all_conversations()
        return {"deleted": deleted}

    @app.delete("/api/conversations/{conversation_id}")
    async def delete_conversation(conversation_id: str) -> dict[str, Any]:
        if not ctx.storage.delete_conversation(conversation_id):
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {"deleted": True, "id": conversation_id}

    # --- Local RAG ---

    @app.get("/api/rag/documents")
    async def list_rag_documents() -> list[dict[str, Any]]:
        return [d.model_dump() for d in ctx.storage.list_documents()]

    @app.post("/api/rag/ingest/text")
    async def ingest_rag_text(req: IngestTextRequest) -> dict[str, Any]:
        try:
            res = await ctx.rag.ingest_text(req.title, req.source, req.text)
            return res.model_dump()
        except Exception as exc:
            raise _http_error(400, exc) from exc

    @app.post("/api/rag/ingest/path")
    async def ingest_rag_path(req: IngestPathRequest) -> dict[str, Any]:
        try:
            target = resolve_ingest_path(ctx.settings, req.path)
        except PathNotAllowedError as exc:
            raise _http_error(403, exc) from exc
        try:
            if target.is_dir():
                results = await ctx.rag.ingest_directory(target, recursive=req.recursive)
                return {
                    "ingested": len(results),
                    "items": [r.model_dump() for r in results],
                }
            res = await ctx.rag.ingest_file(target)
            return {"ingested": 1, "items": [res.model_dump()]}
        except Exception as exc:
            raise _http_error(400, exc) from exc

    @app.delete("/api/rag/documents/{document_id}")
    async def delete_rag_document(document_id: int) -> dict[str, Any]:
        if not ctx.storage.delete_document(document_id):
            raise HTTPException(status_code=404, detail="Document not found")
        return {"deleted": True, "id": document_id}

    @app.post("/api/rag/search")
    async def search_rag(req: SearchRagRequest) -> list[dict[str, Any]]:
        hits = await ctx.rag.retrieve(req.query, top_k=req.top_k)
        return [h.model_dump() for h in hits]

    # --- DevDocs documentation sets ---
    #
    # The only part of Tico that requires the internet. Everything else runs
    # from disk, so these endpoints state the dependency rather than hiding it:
    # a failed catalogue fetch answers 503 with the code "devdocs_offline",
    # which the client turns into "you are offline" instead of a stack trace.

    @app.get("/api/devdocs/catalog")
    async def devdocs_catalog() -> dict[str, Any]:
        try:
            entries = await asyncio.to_thread(fetch_docs_index)
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "devdocs_offline", "message": describe(exc)},
            ) from exc
        installed = installed_docsets(ctx.storage)
        return {
            "items": [
                {
                    "slug": e.slug,
                    "name": e.name,
                    "version": e.version,
                    "release": e.release,
                    "db_size": e.db_size,
                    "attribution": e.attribution,
                    "installed": e.slug in installed,
                    "too_large": e.db_size > MAX_DB_BYTES,
                }
                for e in entries
            ],
            "max_db_bytes": MAX_DB_BYTES,
        }

    @app.get("/api/devdocs/installed")
    async def devdocs_installed() -> list[dict[str, Any]]:
        return [
            {"slug": slug, "documents": docs, "chunks": chunks}
            for slug, (docs, chunks) in sorted(installed_docsets(ctx.storage).items())
        ]

    @app.get("/api/devdocs/job")
    async def devdocs_job() -> dict[str, Any]:
        job = ctx.docset_indexer.job
        return {"job": job.as_dict() if job else None, "busy": ctx.docset_indexer.busy}

    @app.post("/api/devdocs/index")
    async def devdocs_index(req: IndexDocsetRequest) -> dict[str, Any]:
        slug = req.slug.strip()
        if not slug:
            raise HTTPException(
                status_code=400, detail={"code": "devdocs_slug", "message": "slug is required"}
            )
        try:
            job = ctx.docset_indexer.start(ctx.rag, slug, slug)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "devdocs_busy", "message": describe(exc)},
            ) from exc
        return job.as_dict()

    @app.post("/api/devdocs/cancel")
    async def devdocs_cancel() -> dict[str, Any]:
        return {"cancelled": ctx.docset_indexer.cancel()}

    @app.delete("/api/devdocs/{slug}")
    async def devdocs_remove(slug: str) -> dict[str, Any]:
        removed = remove_docset(ctx.storage, slug)
        if removed == 0:
            raise HTTPException(status_code=404, detail="Docset not indexed")
        return {"slug": slug, "removed": removed}

    return app
