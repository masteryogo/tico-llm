"""Modelos Pydantic v2 derivados dos arquivos .proto oficiais do Gemini (v1beta).

Source metadata:
- Laboratory: gemini
- API: Generative Language API (v1beta)
- Source: schemas/official/gemini/*.proto (commit 33303189ec9ea268e54e0bf1cf86fa933ebfc394)
- Extracted at: 2026-12-15
- Nature: derived
"""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class GeminiPart(BaseModel):
    text: str | None = None
    inlineData: dict[str, str] | None = None
    fileData: dict[str, str] | None = None
    functionCall: dict[str, Any] | None = None
    functionResponse: dict[str, Any] | None = None
    executableCode: dict[str, Any] | None = None
    codeExecutionResult: dict[str, Any] | None = None
    videoMetadata: dict[str, Any] | None = None
    thought: bool | None = None
    thoughtSignature: str | None = None
    partMetadata: dict[str, Any] | None = None


class GeminiContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "model", "function"] | None = None
    parts: list[GeminiPart] = Field(min_length=1)


class ThinkingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    includeThoughts: bool | None = None
    thinkingBudget: int | None = Field(default=None, ge=0)
    thinkingLevel: Literal["MINIMAL", "LOW", "MEDIUM", "HIGH"] | None = None


class GenerationConfig(BaseModel):
    stopSequences: list[str] | None = None
    responseMimeType: str | None = None
    responseSchema: dict[str, Any] | None = None
    responseJsonSchema: dict[str, Any] | None = None
    responseModalities: list[Literal["TEXT", "IMAGE", "AUDIO"]] | None = None
    candidateCount: int | None = Field(default=None, ge=1)
    maxOutputTokens: int | None = Field(default=None, ge=1)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    topP: float | None = Field(default=None, ge=0.0, le=1.0)
    topK: int | None = Field(default=None, ge=1)
    seed: int | None = None
    thinkingConfig: ThinkingConfig | None = None


class GenerateContentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contents: list[GeminiContent] = Field(min_length=1)
    systemInstruction: GeminiContent | None = None
    tools: list[dict[str, Any]] | None = None
    toolConfig: dict[str, Any] | None = None
    safetySettings: list[dict[str, str]] | None = None
    generationConfig: GenerationConfig | None = None
    cachedContent: str | None = None


class UsageMetadata(BaseModel):
    promptTokenCount: int | None = Field(default=None, ge=0)
    cachedContentTokenCount: int | None = Field(default=None, ge=0)
    candidatesTokenCount: int | None = Field(default=None, ge=0)
    thoughtsTokenCount: int | None = Field(default=None, ge=0)
    toolUsePromptTokenCount: int | None = Field(default=None, ge=0)
    totalTokenCount: int | None = Field(default=None, ge=0)


class GenerateContentResponse(BaseModel):
    candidates: list[dict[str, Any]] | None = None
    promptFeedback: dict[str, Any] | None = None
    usageMetadata: UsageMetadata | None = None
    modelVersion: str | None = None
    responseId: str | None = None


class GeminiErrorDetail(BaseModel):
    code: int
    message: str
    status: str
    details: list[dict[str, Any]] | None = None


class GeminiErrorResponse(BaseModel):
    error: GeminiErrorDetail
