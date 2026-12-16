# OpenAI — Chat Completions API (`/v1/chat/completions`)

**Fonte oficial:** `schemas/official/openai/openapi.yaml` (OpenAPI 3.1.0, spec `2.3.0`, commit `840890ea`) e `openai/openai-python` (`v3.9.0`).

---

## 1. Contrato HTTP

- **Endpoint:** `POST https://api.openai.com/v1/chat/completions`
- **Autenticação:** `Authorization: Bearer <OPENAI_API_KEY>`
- **Headers opcionais:** `OpenAI-Organization`, `OpenAI-Project`
- **Content-Type:** `application/json` (resposta `application/json` ou `text/event-stream` quando `stream: true`)

---

## 2. Estrutura de Mensagens e Roles

| Role | Semântica | `content` aceito | Campos extras |
| :--- | :--- | :--- | :--- |
| `developer` | Instruções do desenvolvedor com precedência sobre `user` (modelos modernos / o-series) | `string` ou array de `{type: "text", text}` | `name` |
| `system` | Instruções de sistema (legado / compatibilidade ampla) | `string` ou array de `{type: "text", text}` | `name` |
| `user` | Entrada do usuário (texto ou multimodal) | `string` ou array (`text`, `image_url`, `input_audio`, `file`) | `name` |
| `assistant` | Resposta anterior do modelo | `string`, array de `text`/`refusal`, ou `null` (quando há `tool_calls`) | `tool_calls[]`, `refusal`, `audio` |
| `tool` | Resultado da execução de uma tool call | `string` ou array de `text` | **`tool_call_id`** (obrigatório) |

### Regra crítica de Tool Calling em Chat Completions
1. O modelo retorna `finish_reason: "tool_calls"` e `choices[0].message.tool_calls[]`, onde `function.arguments` é uma **string JSON serializada** (não um objeto JSON já parseado).
2. O cliente deve reenviar a mensagem `assistant` (com `tool_calls`) seguida de **uma mensagem `role: "tool"` para cada `tool_call_id`**.
3. `parallel_tool_calls` (default `true`): permite múltiplas chamadas no mesmo turno; desabilite (`false`) quando o ambiente exigir execução estritamente sequencial.

---

## 3. Structured Outputs vs. JSON Mode

| Modo | `response_format` | Garantias |
| :--- | :--- | :--- |
| Texto livre | `{"type": "text"}` | Padrão. |
| JSON Mode | `{"type": "json_object"}` | Garante JSON sintaticamente válido, **sem** garantir aderência a schema; requer instrução mencionando JSON no prompt. |
| Structured Outputs | `{"type": "json_schema", "json_schema": {"name": "...", "strict": true, "schema": {...}}}` | Decodificação restrita (constrained decoding) ao subset suportado de JSON Schema; exige `additionalProperties: false` e todos os campos listados em `required` quando `strict: true`. Pode retornar `message.refusal` em vez de `content`. |

---

## 4. Reasoning em Chat Completions

- Parâmetro `reasoning_effort`: `"none" | "minimal" | "low" | "medium" | "high" | "xhigh" | "max"` (disponibilidade depende do modelo).
- **Diferença crítica:** Chat Completions **não expõe** texto de raciocínio nem resumo de raciocínio (`reasoning` summary) — apenas contabiliza `usage.completion_tokens_details.reasoning_tokens`. Para resumos de raciocínio ou `encrypted_content` (ZDR / stateless multi-turn), é obrigatório usar a **Responses API (`/v1/responses`)**.
- Em modelos de raciocínio, `max_tokens` é rejeitado/deprecated; use `max_completion_tokens` (que engloba tokens de raciocínio + resposta visível).

---

## 5. Formato de Erros e Status Codes

| HTTP Status | `error.type` típico | Significado |
| :--- | :--- | :--- |
| `400` | `invalid_request_error` | Parâmetro inválido, schema malformado ou contexto excedido (`context_length_exceeded`). |
| `401` | `authentication_error` | Chave ausente ou inválida. |
| `403` | `permission_error` | Sem acesso ao modelo/organização/região. |
| `404` | `not_found_error` | Modelo ou recurso inexistente. |
| `429` | `rate_limit_error` / `insufficient_quota` | Limite de RPM/TPM atingido ou cota esgotada. |
| `500` / `503` | `server_error` / `service_unavailable` | Erro interno ou sobrecarga transitória. |
