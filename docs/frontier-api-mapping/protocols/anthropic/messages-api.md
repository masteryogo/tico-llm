# Anthropic — Messages API (`/v1/messages`)

**Fontes oficiais:** `schemas/official/anthropic/*.py` (`anthropic-sdk-python` `v2.9.0`, commit `4bc3abba`) e documentação oficial Anthropic (`anthropic-version: 2026-10-21`).

---

## 1. Contrato HTTP e Headers Obrigatórios

- **Endpoint:** `POST https://api.anthropic.com/v1/messages`
- **Autenticação:** `Authorization: Bearer <ANTHROPIC_API_KEY>` (padrão SDKs v2.x) ou `x-api-key: <ANTHROPIC_API_KEY>` (legado amplamente suportado).
- **Header obrigatório:** `anthropic-version: 2026-10-21` (ou legado `2023-06-01`).
- **Header de betas:** `anthropic-beta: <beta-flag-1>,<beta-flag-2>` (ex.: `interleaved-thinking-2025-05-14`, `files-api-2025-04-14`, `mcp-client-2025-04-04`).
- **Campo obrigatório peculiar:** **`max_tokens`** é sempre obrigatório no request (ao contrário de OpenAI e Gemini).

---

## 2. Mensagens, Roles e Alternância

- **Apenas 2 roles em `messages[]`:** `"user"` e `"assistant"`.
- **System prompt:** **NÃO** é um item de `messages[]` — é um campo top-level `system` (`string` ou array de `{type: "text", text, cache_control?}`).
- **Primeira mensagem:** Deve ter `role: "user"`.
- **Prefill:** Se a última mensagem de `messages[]` tiver `role: "assistant"`, o modelo continua a partir daquele prefixo (recurso suportado conforme versão do modelo; documentado em `message.py`).
- **Tool results:** Não existe role `"tool"` separado. Resultados de ferramentas são enviados como blocos `{type: "tool_result", tool_use_id, content, is_error?}` dentro de uma mensagem `role: "user"`, imediatamente após o turno `assistant` que emitiu `tool_use`.

---

## 3. Tool Use (Function Calling)

- Definição em `tools[]`: `name`, `description`, **`input_schema`** (JSON Schema com `type: "object"`), `strict?`, `cache_control?`.
- Chamada do modelo (`content[]` do `assistant`): `{ "type": "tool_use", "id": "toolu_...", "name": "...", "input": { ... } }`.
  - **Diferença crítica vs. OpenAI:** `input` já é um **objeto JSON parseado**, não uma string JSON serializada (exceto durante streaming, onde chega como `input_json_delta` em string).
- `tool_choice`: objeto discriminado (`{"type": "auto"}`, `{"type": "any"}`, `{"type": "none"}`, `{"type": "tool", "name": "..."}`) — opcionalmente com `disable_parallel_tool_use: true`.
- `stop_reason`: `"tool_use"` quando o modelo aguarda execução de ferramenta do cliente; `"pause_turn"` quando pausa turno longo de server tool.

---

## 4. Erros e Status Codes

Envelope: `{"type": "error", "error": {"type": "<error_type>", "message": "..."}, "request_id": "req_..."}`.

| HTTP Status | `error.type` | Significado |
| :--- | :--- | :--- |
| `400` | `invalid_request_error` | Erro de validação (ex.: `max_tokens` ausente ou bloco `thinking` modificado). |
| `401` | `authentication_error` | API key inválida ou ausente. |
| `403` | `permission_error` | Sem permissão para o recurso/modelo. |
| `404` | `not_found_error` | Recurso inexistente. |
| `413` | `request_too_large` | Payload excede limite máximo de bytes da requisição. |
| `429` | `rate_limit_error` | Limite de RPM/ITPM/OTPM excedido. |
| `500` | `api_error` | Erro interno inesperado. |
| `529` | `overloaded_error` | Sobrecarga temporária (status específico Anthropic; tratar como retryable com backoff). |
