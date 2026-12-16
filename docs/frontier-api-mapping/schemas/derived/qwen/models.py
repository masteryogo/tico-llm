"""Modelos Pydantic v2 derivados da API DashScope (Qwen / Alibaba Cloud Model Studio).

Source metadata:
- Laboratory: qwen
- API: DashScope Native API (/api/v1) & OpenAI-Compatible Mode (/compatible-mode/v1)
- Source: schemas/official/qwen/*.py (dashscope-sdk-python v2.1.6, commit 4380f0ce)
- Extracted at: 2026-12-15
- Nature: derived
"""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class DashScopeMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict[str, Any]] | None = None
    reasoning_content: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None


class DashScopeInput(BaseModel):
    prompt: str | None = None
    messages: list[DashScopeMessage] | None = None


class DashScopeParameters(BaseModel):
    result_format: Literal["text", "message"] = "message"
    max_tokens: int | None = Field(default=None, ge=1)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, gt=0.0, le=1.0)
    top_k: int | None = Field(default=None, ge=0)
    enable_thinking: bool | None = None
    thinking_budget: int | None = Field(default=None, ge=1)
    enable_search: bool | None = None
    incremental_output: bool | None = False
    response_format: dict[str, Any] | None = None
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None


class DashScopeGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1)
    input: DashScopeInput
    parameters: DashScopeParameters | None = None


class DashScopeUsage(BaseModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    prompt_tokens_details: dict[str, int] | None = None
    output_tokens_details: dict[str, int] | None = None


class DashScopeGenerationResponse(BaseModel):
    request_id: str
    output: dict[str, Any]
    usage: DashScopeUsage | None = None


class DashScopeNativeError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str
    request_id: str
