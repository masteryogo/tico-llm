# Google Gemini — `generateContent` API (`v1beta` / `v1`)

**Fontes oficiais:** `schemas/official/gemini/generative_service.proto`, `content.proto` (`googleapis` commit `33303189`), `google-genai` (`v3.9.0`).

---

## 1. Contrato HTTP, Modelo na URL e Autenticação

- **Endpoint síncrono:** `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`
- **Endpoint streaming:** `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse`
- **Autenticação:** Header `x-goog-api-key: <GEMINI_API_KEY>` (preferencial) ou query param `?key=<GEMINI_API_KEY>`.
- **Particularidade estrutural:** O identificador do modelo vai **no path da URL** (`models/gemini-2.5-pro:generateContent`), **não** dentro do JSON body.
- **Convenção de nomes:** Protobuf usa `snake_case`; a transcodificação REST JSON oficial usa **`camelCase`** (`systemInstruction`, `generationConfig`, `inlineData`, `thoughtSignature`).

---

## 2. Mensagens (`contents[]`) e Roles

- **Roles:** `"user"`, `"model"` (equivalente a `assistant`), e `"function"` (opcional para retorno de `functionResponse`, embora `"user"` com part `functionResponse` também seja amplamente aceito).
- **System prompt:** Campo top-level `systemInstruction` (um objeto `Content` com `parts[]`, tipicamente sem `role`).
- **Conteúdo:** Todo turno contém `parts[]` — **não** há atalho `content: "string"` como em OpenAI/Anthropic. Cada `Part` é uma união `oneof data` (`text`, `inlineData`, `fileData`, `functionCall`, `functionResponse`, `executableCode`, `codeExecutionResult`).

---

## 3. Function Calling e Structured Outputs

### Function Calling
- Declaração em `tools[].functionDeclarations[]`: `name`, `description`, `parameters` (subset OpenAPI 3.0 com tipos `UPPERCASE`: `OBJECT`, `STRING`, `INTEGER`) ou `parametersJsonSchema` (JSON Schema padrão em versões recentes).
- Controle via `toolConfig.functionCallingConfig`: `mode` (`AUTO | ANY | NONE | VALIDATED`) e `allowedFunctionNames[]`.
- Retorno do modelo: `Part.functionCall` com `name`, `args` (objeto JSON já parseado!) e opcionalmente `id` + **`thoughtSignature`** (obrigatório reenviar no turno seguinte em modelos Gemini 3/4!).
- Resposta da ferramenta: `Part.functionResponse` com `name`, `response` (objeto JSON — **não** string pura; envolva valores escalares em `{"output": ...}` ou `{"result": ...}`).

### Structured Outputs
- `generationConfig.responseMimeType: "application/json"` + `responseSchema` (OpenAPI 3.0 subset) ou `responseJsonSchema` (JSON Schema completo com `anyOf`, `$ref`, `minimum`/`maximum`).
- **Nota de compatibilidade:** Evite travar `responseSchema` global simultaneamente com function calling aberto sem configurar `toolConfig` adequadamente.

---

## 4. Erros (`google.rpc.Status`)

Envelope padrão Google API: `{"error": {"code": 400, "message": "...", "status": "INVALID_ARGUMENT", "details": [...]}}`.

| HTTP | `error.status` | Significado |
| :--- | :--- | :--- |
| `400` | `INVALID_ARGUMENT` / `FAILED_PRECONDITION` | Payload inválido, `thoughtSignature` ausente ou `thinkingBudget` incompatível com geração do modelo. |
| `403` | `PERMISSION_DENIED` | Chave inválida ou sem permissão. |
| `404` | `NOT_FOUND` | Modelo, arquivo ou `cachedContent` não encontrado. |
| `429` | `RESOURCE_EXHAUSTED` | Rate limit / quota excedida. |
| `500` / `503` / `504` | `INTERNAL` / `UNAVAILABLE` / `DEADLINE_EXCEEDED` | Erros transitórios do serviço. |
