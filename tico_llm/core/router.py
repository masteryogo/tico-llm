"""Transparent hybrid router: Offline Local, Auto, and Cloud Free with 429 rotation."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

from pydantic import BaseModel, Field

from tico_llm.core.catalog import CATALOG_BY_ID
from tico_llm.core.config import RoutingMode, TicoSettings
from tico_llm.core.errors import ModelNotDownloadedError
from tico_llm.core.local_runtime import LocalLlamaRuntime
from tico_llm.core.providers import (
    CloudProviderClient,
    ProviderError,
    ProviderName,
    ProviderStatus,
    build_cloud_providers,
)


class RouteAttempt(BaseModel):
    provider: ProviderName
    model: str
    status: str
    detail: str | None = None


class RouteMeta(BaseModel):
    """Transparency metadata included in every response so the user knows which engine ran."""

    provider: ProviderName
    model: str
    mode: RoutingMode
    fallback_used: bool = False
    attempts: list[RouteAttempt] = Field(default_factory=list)
    latency_ms: float = 0.0

    def to_headers(self) -> dict[str, str]:
        return {
            "X-Tico-Provider": self.provider,
            "X-Tico-Model": self.model,
            "X-Tico-Mode": self.mode,
            "X-Tico-Fallback": "true" if self.fallback_used else "false",
        }


class RoutedCompletion(BaseModel):
    response: dict[str, Any]
    meta: RouteMeta


class RoutedStream:
    """Async SSE stream bundled with transparent routing metadata."""

    def __init__(self, stream: AsyncIterator[str], meta: RouteMeta) -> None:
        self._stream = stream
        self.meta = meta

    async def __aiter__(self) -> AsyncIterator[str]:
        injected = False
        async for chunk in self._stream:
            if not injected and chunk.startswith("data: ") and not chunk.startswith("data: [DONE]"):
                raw = chunk[len("data: ") :].strip()
                try:
                    obj = json.loads(raw)
                    if isinstance(obj, dict):
                        obj["tico"] = self.meta.model_dump()
                        chunk = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
                        injected = True
                except json.JSONDecodeError:
                    pass
            yield chunk


class HybridRouter:
    """Routes chat completions across Cloud Free providers and local llama-server."""

    def __init__(
        self,
        settings: TicoSettings,
        local_runtime: LocalLlamaRuntime,
        cloud_providers: list[CloudProviderClient] | None = None,
    ) -> None:
        self.settings = settings
        self.local_runtime = local_runtime
        self.cloud_providers = (
            cloud_providers if cloud_providers is not None else build_cloud_providers(settings)
        )
        self._provider_map: dict[ProviderName, CloudProviderClient] = {
            p.name: p for p in self.cloud_providers
        }

    def reload_settings(self, settings: TicoSettings) -> None:
        self.settings = settings
        self.cloud_providers = build_cloud_providers(settings)
        self._provider_map = {p.name: p for p in self.cloud_providers}

    def provider_statuses(self) -> list[ProviderStatus]:
        local_status = self.local_runtime.status()
        statuses: list[ProviderStatus] = [
            ProviderStatus(
                name="local",
                configured=True,
                available=local_status.state == "ready",
                model=local_status.model_id or (self.settings.default_local_model or "auto"),
                cooldown_remaining_s=0.0,
                last_error=local_status.error,
            )
        ]
        statuses.extend(p.status() for p in self.cloud_providers)
        return statuses

    def _resolve_explicit_target(
        self, requested_model: str | None
    ) -> tuple[ProviderName | None, str | None]:
        """Parse explicit prefixes like `groq/llama-...`, `local/qwen2.5-3b-q4`, or catalog IDs."""
        if not requested_model or requested_model in {"auto", "tico", "default"}:
            return None, None
        if "/" in requested_model:
            prefix, rest = requested_model.split("/", 1)
            if prefix in {"local", "groq", "gemini", "openrouter"}:
                return prefix, rest  # type: ignore[return-value]
        if requested_model in CATALOG_BY_ID:
            return "local", requested_model
        return None, requested_model

    def _plan_candidates(
        self,
        mode: RoutingMode,
        requested_model: str | None,
    ) -> list[tuple[ProviderName, str | None]]:
        """Build ordered list of (provider, model_override) to attempt."""
        explicit_provider, model_override = self._resolve_explicit_target(requested_model)

        if mode == "local" or explicit_provider == "local":
            return [("local", model_override)]

        candidates: list[tuple[ProviderName, str | None]] = []

        if explicit_provider in self._provider_map:
            candidates.append((explicit_provider, model_override))
            for p in self.cloud_providers:
                if p.name != explicit_provider and p.is_available():
                    candidates.append((p.name, None))
            candidates.append(("local", None))
            return candidates

        # In both `auto` and `cloud_free`, try available Cloud Free providers in order
        # (rotating past any in 429 cooldown) and always keep `local` as safe fallback.
        for p in self.cloud_providers:
            if p.is_available():
                candidates.append((p.name, None))

        candidates.append(("local", model_override if model_override in CATALOG_BY_ID else None))
        return candidates

    async def _ensure_local_ready(self, model_override: str | None) -> str:
        # start() holds the runtime lock for the entire download, so a request
        # that simply awaited it would block for gigabytes and then fail on the
        # client's read timeout with nothing to show for the wait. Refuse now,
        # and say how far along the download is.
        in_flight = self.local_runtime.download_progress
        if in_flight is not None:
            pct = in_flight.fraction
            progress = f" ({pct:.0%} done)" if pct is not None else ""
            raise ModelNotDownloadedError(
                f"Still downloading {in_flight.model_id}{progress}.",
                hint="Weights load automatically once the download finishes.",
            )

        if not self.local_runtime.is_ready or (
            model_override and self.local_runtime.active_model_id != model_override
        ):
            status = await self.local_runtime.start(
                model_id=model_override,
                auto_download=False,
            )
            return status.model_id or "local"
        return self.local_runtime.active_model_id or "local"

    async def complete(
        self,
        payload: dict[str, Any],
        mode: RoutingMode | None = None,
    ) -> RoutedCompletion:
        """Execute a non-streaming chat completion with 429 rotation and local fallback."""
        active_mode = mode or self.settings.routing_mode
        requested_model = payload.get("model")
        candidates = self._plan_candidates(active_mode, requested_model)
        attempts: list[RouteAttempt] = []
        started = time.perf_counter()

        for idx, (provider_name, model_override) in enumerate(candidates):
            if provider_name == "local":
                try:
                    local_model = await self._ensure_local_ready(model_override)
                    raw_resp = await self.local_runtime.chat_completion(
                        {**payload, "model": local_model}
                    )
                    latency_ms = round((time.perf_counter() - started) * 1000, 1)
                    meta = RouteMeta(
                        provider="local",
                        # What answered, not what was asked for. llama-server
                        # reports its own --alias, so a stale server left over
                        # from an earlier model is named here instead of being
                        # papered over with the id the caller requested.
                        model=raw_resp.get("model") or local_model,
                        mode=active_mode,
                        fallback_used=idx > 0 or bool(attempts),
                        attempts=attempts,
                        latency_ms=latency_ms,
                    )
                    raw_resp["tico"] = meta.model_dump()
                    return RoutedCompletion(response=raw_resp, meta=meta)
                except Exception as exc:
                    attempts.append(
                        RouteAttempt(
                            provider="local",
                            model=model_override or (self.local_runtime.active_model_id or "auto"),
                            status="error",
                            detail=str(exc),
                        )
                    )
                    continue

            client = self._provider_map[provider_name]
            target_model = model_override or client.spec.default_model
            try:
                raw_resp = await client.chat_completion(payload, model_override=model_override)
                latency_ms = round((time.perf_counter() - started) * 1000, 1)
                meta = RouteMeta(
                    provider=provider_name,
                    model=raw_resp.get("model") or target_model,
                    mode=active_mode,
                    fallback_used=idx > 0 or bool(attempts),
                    attempts=attempts,
                    latency_ms=latency_ms,
                )
                raw_resp["tico"] = meta.model_dump()
                return RoutedCompletion(response=raw_resp, meta=meta)
            except ProviderError as exc:
                attempts.append(
                    RouteAttempt(
                        provider=provider_name,
                        model=target_model,
                        status="rate_limited" if exc.is_rate_limited else "error",
                        detail=str(exc),
                    )
                )

        summary = "; ".join(f"{a.provider}: {a.detail}" for a in attempts) or "nenhum motor ativo"
        raise RuntimeError(f"Todos os motores falharam ({active_mode}): {summary}")

    async def stream(
        self,
        payload: dict[str, Any],
        mode: RoutingMode | None = None,
    ) -> RoutedStream:
        """Execute a streaming chat completion with upfront 429 rotation and local fallback."""
        active_mode = mode or self.settings.routing_mode
        requested_model = payload.get("model")
        candidates = self._plan_candidates(active_mode, requested_model)
        attempts: list[RouteAttempt] = []
        started = time.perf_counter()

        for idx, (provider_name, model_override) in enumerate(candidates):
            if provider_name == "local":
                try:
                    local_model = await self._ensure_local_ready(model_override)
                    raw_stream = self.local_runtime.stream_chat_completion(
                        {**payload, "model": local_model}
                    )
                    meta = RouteMeta(
                        provider="local",
                        model=local_model,
                        mode=active_mode,
                        fallback_used=idx > 0 or bool(attempts),
                        attempts=attempts,
                        latency_ms=round((time.perf_counter() - started) * 1000, 1),
                    )
                    return RoutedStream(raw_stream, meta)
                except Exception as exc:
                    attempts.append(
                        RouteAttempt(
                            provider="local",
                            model=model_override or (self.local_runtime.active_model_id or "auto"),
                            status="error",
                            detail=str(exc),
                        )
                    )
                    continue

            client = self._provider_map[provider_name]
            target_model = model_override or client.spec.default_model
            try:
                raw_stream = await client.open_stream(payload, model_override=model_override)
                meta = RouteMeta(
                    provider=provider_name,
                    model=target_model,
                    mode=active_mode,
                    fallback_used=idx > 0 or bool(attempts),
                    attempts=attempts,
                    latency_ms=round((time.perf_counter() - started) * 1000, 1),
                )
                return RoutedStream(raw_stream, meta)
            except ProviderError as exc:
                attempts.append(
                    RouteAttempt(
                        provider=provider_name,
                        model=target_model,
                        status="rate_limited" if exc.is_rate_limited else "error",
                        detail=str(exc),
                    )
                )

        summary = "; ".join(f"{a.provider}: {a.detail}" for a in attempts) or "nenhum motor ativo"
        raise RuntimeError(f"Todos os motores falharam ({active_mode}): {summary}")
