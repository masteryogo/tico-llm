"""Cloud Free OpenAI-compatible providers (Groq, Gemini, OpenRouter :free) with 429 cooldown."""

from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from tico_llm import USER_AGENT
from tico_llm.core.config import TicoSettings

ProviderName = Literal["local", "groq", "gemini", "openrouter"]


#: Credential shapes providers echo back in error bodies (Groq, Gemini, OpenRouter, OpenAI).
_API_KEY_PATTERN = re.compile(
    r"(?:gsk_|sk-or-v1-|sk-or-|sk-|AIza)[A-Za-z0-9_\-]{8,}",
)


class ProviderError(Exception):
    """Raised when a remote provider fails or rate-limits a request."""

    def __init__(
        self,
        provider: ProviderName,
        message: str,
        status_code: int | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.retry_after_s = retry_after_s

    @property
    def is_rate_limited(self) -> bool:
        return self.status_code == 429


class ProviderStatus(BaseModel):
    """Health and cooldown state of a single provider."""

    name: ProviderName
    configured: bool
    available: bool
    model: str
    cooldown_remaining_s: float = 0.0
    last_error: str | None = None


@dataclass
class _ProviderSpec:
    name: ProviderName
    endpoint: str
    api_key: str | None
    default_model: str
    extra_headers: dict[str, str]


class CloudProviderClient:
    """OpenAI-compatible client for a single Cloud Free provider with cooldown tracking."""

    def __init__(self, spec: _ProviderSpec) -> None:
        self.spec = spec
        self._cooldown_until: float = 0.0
        self._last_error: str | None = None

    @property
    def name(self) -> ProviderName:
        return self.spec.name

    @property
    def configured(self) -> bool:
        return bool(self.spec.api_key and self.spec.api_key.strip())

    def cooldown_remaining(self) -> float:
        rem = self._cooldown_until - time.monotonic()
        return round(max(0.0, rem), 1)

    def is_available(self) -> bool:
        return self.configured and self.cooldown_remaining() <= 0.0

    def mark_cooldown(self, seconds: float, reason: str) -> None:
        self._cooldown_until = time.monotonic() + max(5.0, seconds)
        self._last_error = reason

    def mark_success(self) -> None:
        self._cooldown_until = 0.0
        self._last_error = None

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name=self.name,
            configured=self.configured,
            available=self.is_available(),
            model=self.spec.default_model,
            cooldown_remaining_s=self.cooldown_remaining(),
            last_error=self._last_error,
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.spec.api_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        headers.update(self.spec.extra_headers)
        return headers

    def _build_payload(
        self,
        payload: dict[str, Any],
        model_override: str | None = None,
        stream: bool = False,
    ) -> dict[str, Any]:
        # Forward standard OpenAI fields only so providers don't reject custom extensions
        allowed_keys = {
            "messages",
            "temperature",
            "top_p",
            "max_tokens",
            "stop",
            "presence_penalty",
            "frequency_penalty",
            "seed",
            "response_format",
            "tools",
            "tool_choice",
        }
        clean = {k: v for k, v in payload.items() if k in allowed_keys and v is not None}
        clean["model"] = model_override or self.spec.default_model
        clean["stream"] = stream
        return clean

    @staticmethod
    def _parse_retry_after(resp: httpx.Response) -> float:
        raw = resp.headers.get("retry-after")
        if raw:
            try:
                return max(5.0, min(600.0, float(raw)))
            except ValueError:
                pass
        return 60.0

    def _redact(self, text: str) -> str:
        """Strip credentials before an upstream error body reaches logs or the UI.

        Providers commonly echo the rejected key in 401 bodies, and this text
        is surfaced to the user and written to the daemon log.
        """
        cleaned = text
        key = self.spec.api_key
        if key and len(key) >= 8:
            cleaned = cleaned.replace(key, "[redacted]")
        return _API_KEY_PATTERN.sub("[redacted]", cleaned)

    def _handle_http_error(self, resp: httpx.Response, body_text: str) -> ProviderError:
        snippet = self._redact(body_text.strip())[:240]
        if resp.status_code == 429:
            retry_s = self._parse_retry_after(resp)
            self.mark_cooldown(retry_s, f"429 rate limited ({retry_s:.0f}s)")
            return ProviderError(
                self.name,
                f"{self.name} rate limited (429): {snippet}",
                status_code=429,
                retry_after_s=retry_s,
            )
        if resp.status_code in {401, 403}:
            self.mark_cooldown(300.0, f"auth error ({resp.status_code})")
            return ProviderError(
                self.name,
                f"{self.name} auth error ({resp.status_code}): {snippet}",
                status_code=resp.status_code,
                retry_after_s=300.0,
            )
        if resp.status_code >= 500:
            self.mark_cooldown(30.0, f"server error ({resp.status_code})")
            return ProviderError(
                self.name,
                f"{self.name} server error ({resp.status_code}): {snippet}",
                status_code=resp.status_code,
                retry_after_s=30.0,
            )
        return ProviderError(
            self.name,
            f"{self.name} HTTP {resp.status_code}: {snippet}",
            status_code=resp.status_code,
        )

    async def chat_completion(
        self,
        payload: dict[str, Any],
        model_override: str | None = None,
    ) -> dict[str, Any]:
        req_body = self._build_payload(payload, model_override=model_override, stream=False)
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=5.0, read=60.0, write=15.0, pool=5.0)
            ) as client:
                resp = await client.post(
                    self.spec.endpoint,
                    headers=self._headers(),
                    json=req_body,
                )
        except httpx.HTTPError as exc:
            self.mark_cooldown(20.0, f"network error: {type(exc).__name__}")
            raise ProviderError(self.name, f"{self.name} network error: {exc}") from exc

        if resp.status_code >= 400:
            raise self._handle_http_error(resp, resp.text)

        self.mark_success()
        return resp.json()

    async def open_stream(
        self,
        payload: dict[str, Any],
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Validate upstream stream handshake before yielding SSE lines so 429 triggers rotation."""
        req_body = self._build_payload(payload, model_override=model_override, stream=True)
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5.0, read=90.0, write=15.0, pool=5.0)
        )
        try:
            req = client.build_request(
                "POST",
                self.spec.endpoint,
                headers=self._headers(),
                json=req_body,
            )
            resp = await client.send(req, stream=True)
        except httpx.HTTPError as exc:
            await client.aclose()
            self.mark_cooldown(20.0, f"network error: {type(exc).__name__}")
            raise ProviderError(self.name, f"{self.name} network error: {exc}") from exc

        if resp.status_code >= 400:
            body_bytes = await resp.aread()
            await resp.aclose()
            await client.aclose()
            raise self._handle_http_error(resp, body_bytes.decode("utf-8", errors="replace"))

        self.mark_success()

        async def _iter_lines() -> AsyncIterator[str]:
            try:
                async for line in resp.aiter_lines():
                    if line:
                        yield line + "\n\n"
            finally:
                await resp.aclose()
                await client.aclose()

        return _iter_lines()


def build_cloud_providers(settings: TicoSettings) -> list[CloudProviderClient]:
    """Instantiate the ordered Cloud Free provider pool (Groq -> Gemini -> OpenRouter)."""
    specs = [
        _ProviderSpec(
            name="groq",
            endpoint="https://api.groq.com/openai/v1/chat/completions",
            api_key=settings.groq_api_key,
            default_model=settings.groq_model,
            extra_headers={},
        ),
        _ProviderSpec(
            name="gemini",
            endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            api_key=settings.gemini_api_key,
            default_model=settings.gemini_model,
            extra_headers={},
        ),
        _ProviderSpec(
            name="openrouter",
            endpoint="https://openrouter.ai/api/v1/chat/completions",
            api_key=settings.openrouter_api_key,
            default_model=settings.openrouter_model,
            extra_headers={
                "HTTP-Referer": "https://github.com/tico/tico",
                "X-Title": "Tico",
            },
        ),
    ]
    return [CloudProviderClient(spec) for spec in specs]
