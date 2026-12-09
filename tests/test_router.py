"""Tests for hybrid router: Offline local, 429 Cloud Free rotation, and local fallback."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from tico_llm.core.config import TicoSettings
from tico_llm.core.local_runtime import RuntimeStatus
from tico_llm.core.providers import CloudProviderClient, ProviderError, _ProviderSpec
from tico_llm.core.router import HybridRouter


class FakeLocalRuntime:
    def __init__(self, model_id: str = "qwen2.5-3b-q4", ready: bool = True) -> None:
        self.active_model_id = model_id
        self.is_ready = ready
        #: Mirrors LocalLlamaRuntime: the router reads it before taking the
        #: runtime lock, because start() holds that lock for a whole download.
        self.download_progress = None
        self.calls: list[dict[str, Any]] = []

    def status(self) -> RuntimeStatus:
        return RuntimeStatus(
            state="ready" if self.is_ready else "stopped",
            model_id=self.active_model_id,
        )

    async def start(
        self, model_id: str | None = None, auto_download: bool = False
    ) -> RuntimeStatus:
        self.is_ready = True
        if model_id:
            self.active_model_id = model_id
        return self.status()

    async def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(payload)
        return {
            "id": "local-1",
            "object": "chat.completion",
            "model": self.active_model_id,
            "choices": [
                {"index": 0, "message": {"role": "assistant", "content": "resposta local"}}
            ],
        }

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        self.calls.append(payload)
        yield 'data: {"choices":[{"delta":{"content":"ola "}}]}\n\n'
        yield 'data: {"choices":[{"delta":{"content":"local"}}]}\n\n'
        yield "data: [DONE]\n\n"


class FakeCloudProvider(CloudProviderClient):
    def __init__(self, name: str, model: str, fail_status: int | None = None) -> None:
        super().__init__(
            _ProviderSpec(
                name=name,  # type: ignore[arg-type]
                endpoint="https://example.invalid",
                api_key="test-key",
                default_model=model,
                extra_headers={},
            )
        )
        self.fail_status = fail_status
        self.calls = 0

    async def chat_completion(
        self, payload: dict[str, Any], model_override: str | None = None
    ) -> dict[str, Any]:
        self.calls += 1
        if self.fail_status == 429:
            self.mark_cooldown(60.0, "429 rate limited")
            raise ProviderError(self.name, "rate limit", status_code=429, retry_after_s=60.0)
        if self.fail_status:
            raise ProviderError(self.name, "boom", status_code=self.fail_status)
        return {
            "id": f"{self.name}-1",
            "object": "chat.completion",
            "model": model_override or self.spec.default_model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": f"resposta de {self.name}"},
                }
            ],
        }

    async def open_stream(
        self, payload: dict[str, Any], model_override: str | None = None
    ) -> AsyncIterator[str]:
        self.calls += 1
        if self.fail_status == 429:
            self.mark_cooldown(60.0, "429 rate limited")
            raise ProviderError(self.name, "rate limit", status_code=429, retry_after_s=60.0)

        async def _gen() -> AsyncIterator[str]:
            yield f'data: {{"choices":[{{"delta":{{"content":"stream {self.name}"}}}}]}}\n\n'
            yield "data: [DONE]\n\n"

        return _gen()


@pytest.mark.asyncio
async def test_offline_local_mode_never_touches_cloud(tmp_path: Path) -> None:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="local")
    local = FakeLocalRuntime()
    groq = FakeCloudProvider("groq", "llama-3.3-70b-versatile")
    router = HybridRouter(settings, local, cloud_providers=[groq])  # type: ignore[arg-type]

    result = await router.complete(
        {"model": "auto", "messages": [{"role": "user", "content": "oi"}]}
    )
    assert result.meta.provider == "local"
    assert result.meta.fallback_used is False
    assert groq.calls == 0
    assert result.response["tico"]["provider"] == "local"


@pytest.mark.asyncio
async def test_429_rotates_across_cloud_free_providers(tmp_path: Path) -> None:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="auto")
    local = FakeLocalRuntime()
    groq = FakeCloudProvider("groq", "llama-3.3-70b-versatile", fail_status=429)
    gemini = FakeCloudProvider("gemini", "gemini-2.5-flash")
    router = HybridRouter(settings, local, cloud_providers=[groq, gemini])  # type: ignore[arg-type]

    result = await router.complete(
        {"model": "auto", "messages": [{"role": "user", "content": "oi"}]}
    )
    assert result.meta.provider == "gemini"
    assert result.meta.fallback_used is True
    assert len(result.meta.attempts) == 1
    assert result.meta.attempts[0].status == "rate_limited"
    assert groq.cooldown_remaining() > 0

    # Second call skips groq immediately because it is in cooldown
    result2 = await router.complete(
        {"model": "auto", "messages": [{"role": "user", "content": "oi2"}]}
    )
    assert result2.meta.provider == "gemini"
    assert groq.calls == 1


@pytest.mark.asyncio
async def test_all_cloud_429_falls_back_to_local_llm(tmp_path: Path) -> None:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="cloud_free")
    local = FakeLocalRuntime()
    groq = FakeCloudProvider("groq", "llama-3.3-70b-versatile", fail_status=429)
    gemini = FakeCloudProvider("gemini", "gemini-2.5-flash", fail_status=429)
    router = HybridRouter(settings, local, cloud_providers=[groq, gemini])  # type: ignore[arg-type]

    result = await router.complete(
        {"model": "auto", "messages": [{"role": "user", "content": "oi"}]}
    )
    assert result.meta.provider == "local"
    assert result.meta.fallback_used is True
    assert len(result.meta.attempts) == 2


@pytest.mark.asyncio
async def test_stream_429_rotates_and_injects_metadata(tmp_path: Path) -> None:
    settings = TicoSettings(data_dir=tmp_path, routing_mode="auto")
    local = FakeLocalRuntime()
    groq = FakeCloudProvider("groq", "llama-3.3-70b-versatile", fail_status=429)
    openrouter = FakeCloudProvider("openrouter", "meta-llama/llama-3.3-70b-instruct:free")
    router = HybridRouter(settings, local, cloud_providers=[groq, openrouter])  # type: ignore[arg-type]

    stream = await router.stream({"model": "auto", "messages": [{"role": "user", "content": "oi"}]})
    assert stream.meta.provider == "openrouter"
    assert stream.meta.fallback_used is True

    chunks = [chunk async for chunk in stream]
    first_json = json.loads(chunks[0][len("data: ") :].strip())
    assert first_json["tico"]["provider"] == "openrouter"
    assert first_json["tico"]["fallback_used"] is True
