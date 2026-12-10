"""Local OpenAI-compatible FastAPI daemon powering CLI, SDK clients, and Tauri desktop app."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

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
    RoutingMode,
    TicoSettings,
    load_settings,
    save_persisted_config,
)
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
from tico_llm.core.router import HybridRouter
from tico_llm.core.storage import PocketStorage

#: Value of ``/health``'s ``service`` field, used by clients to confirm identity.
SERVICE_NAME = "tico"

#: Endpoints reachable without a token so clients can probe a running daemon.
PUBLIC_PATHS = frozenset({"/health"})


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


class LocalStartRequest(BaseModel):
    model_id: str | None = None
    auto_download: bool = True


class ConfigUpdateRequest(BaseModel):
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
        try:
            yield
        finally:
            await ctx.local_runtime.stop()

    app = FastAPI(
        title="Tico Local Daemon",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.ctx = ctx

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "tauri://localhost",
            "http://tauri.localhost",
            "https://tauri.localhost",
        ],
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
            "routing_mode": ctx.settings.routing_mode,
            "local_state": ctx.local_runtime.status().state,
            "auth_required": auth_required,
        }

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

        rag_chunks: list[RetrievedChunk] = []
        messages = list(req.messages)
        if req.use_rag and user_text:
            rag_chunks = await ctx.rag.retrieve(user_text, top_k=req.rag_top_k)
            messages = augment_messages_with_rag(messages, rag_chunks)

        if req.conversation_id and user_text:
            ctx.storage.add_message(req.conversation_id, "user", user_text)

        payload = req.model_dump(
            exclude={"mode", "use_rag", "rag_top_k", "conversation_id"},
            exclude_none=True,
        )
        payload["messages"] = messages

        if req.stream:
            try:
                routed_stream = await ctx.router.stream(payload, mode=effective_mode)
            except Exception as exc:
                raise _http_error(503, exc) from exc

            rag_sources = [c.model_dump() for c in rag_chunks]

            async def _event_generator() -> AsyncIterator[str]:
                collected: list[str] = []
                first_chunk = True
                async for line in routed_stream:
                    if (
                        first_chunk
                        and rag_sources
                        and line.startswith("data: ")
                        and not line.startswith("data: [DONE]")
                    ):
                        try:
                            obj = json.loads(line[6:].strip())
                            if isinstance(obj, dict):
                                obj["rag_sources"] = rag_sources
                                line = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
                        except json.JSONDecodeError:
                            pass
                        first_chunk = False

                    if (
                        req.conversation_id
                        and line.startswith("data: ")
                        and not line.startswith("data: [DONE]")
                    ):
                        try:
                            obj = json.loads(line[6:].strip())
                            delta = (obj.get("choices") or [{}])[0].get("delta") or {}
                            if isinstance(delta.get("content"), str):
                                collected.append(delta["content"])
                        except Exception:
                            pass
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
        # Allow clearing API keys by sending empty string
        for key in ("groq_api_key", "gemini_api_key", "openrouter_api_key"):
            if key in updates and updates[key] == "":
                updates[key] = None
        ctx.settings = save_persisted_config(ctx.settings, updates)
        ctx.local_runtime.settings = ctx.settings
        ctx.router.reload_settings(ctx.settings)
        return ctx.settings.to_public_dict()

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

    return app
