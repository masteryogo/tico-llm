# Google DeepMind / Gemini — Mapeamento Técnico Completo

**Data de consulta:** 2026-12-15  
**Fontes oficiais:** `schemas/official/gemini/*.proto` (`googleapis` commit `33303189`, `google.ai.generativelanguage.v1beta`), `googleapis/python-genai` (`v3.9.0`).

---

## 1. Visão Geral, Autenticação e Camada de Compatibilidade

- **Base URL (Gemini Developer API):** `https://generativelanguage.googleapis.com`
- **Versões de API:** `/v1beta` (recursos mais novos: `thinkingConfig`, `thoughtSignature`, `cachedContents`, `responseJsonSchema`) e `/v1` (estável/GA).
- **Autenticação:** Header `x-goog-api-key: <GEMINI_API_KEY>` (ou query param `?key=...`).
- **Camada OpenAI-compatible:** Google também expõe `/v1beta/openai/chat/completions`, `/v1beta/openai/embeddings`, `/v1beta/openai/models` — porém **não** oferece paridade total com recursos nativos como `videoMetadata`, `cachedContents` explícito ou `groundingMetadata` completo.
- **Paginação:** `pageSize` + `pageToken` → resposta com `nextPageToken`.

---

## 2. Catálogo de Endpoints Relevantes (`v1beta`)

| Domínio | Endpoint | Método | Proto / Observações |
| :--- | :--- | :--- | :--- |
| **Generate Content** | `/v1beta/models/{model}:generateContent` | `POST` | `generative_service.proto` — texto, multimodal, tools, thinking, structured outputs. |
| **Streaming** | `/v1beta/models/{model}:streamGenerateContent?alt=sse` | `POST` | SSE com objetos `GenerateContentResponse`. |
| **Token Counting** | `/v1beta/models/{model}:countTokens` | `POST` | Contagem oficial de tokens (suporta multimodal, tools, systemInstruction). |
| **Embeddings** | `/v1beta/models/{model}:embedContent`, `:batchEmbedContents` | `POST` | Suporta `taskType` (`RETRIEVAL_QUERY`, `RETRIEVAL_DOCUMENT`, etc.) e `outputDimensionality`. |
| **Models** | `/v1beta/models`, `/v1beta/models/{model}` | `GET` | **Inclui metadados ricos:** `inputTokenLimit`, `outputTokenLimit`, `supportedGenerationMethods`, `temperature`, `topP`, `topK`. |
| **Files API** | `/upload/v1beta/files`, `/v1beta/files`, `/v1beta/files/{name}` | `POST` / `GET` / `DELETE` | Upload resumable (até 2 GB por arquivo, retenção 48h) para vídeo/áudio/PDF. |
| **Context Caching** | `/v1beta/cachedContents`, `/v1beta/cachedContents/{name}` | `POST` / `GET` / `PATCH` / `DELETE` | Cache explícito com TTL configurável (`cache_service.proto`). |
| **Batch API** | `/v1beta/models/{model}:batchGenerateContent` / `batches` | `POST` / `GET` | Processamento assíncrono em lote (50% desconto). |
| **Live API (Bidi)** | WebSocket `BidiGenerateContent` | `WS` | Áudio/vídeo bidirecional em tempo real. |
| **Image / Video Gen** | Imagen (`:predict`) / Veo (`:predictLongRunning`) / Gemini native image output | `POST` | Geração nativa via `responseModalities: ["IMAGE"]` ou modelos Imagen/Veo dedicados. |

---

## 3. Mapeamento de Capacidades (Nativo vs. API/Runtime vs. Externo)

| Capacidade | Classificação | Detalhes |
| :--- | :--- | :--- |
| Text / Chat / Streaming SSE | **Nativo** | Baseado em `Content`/`Part` tipados. |
| Thinking (`thinkingConfig` + `thoughtSignature`) | **Condicionado à versão do modelo** | `thinkingBudget` (Gemini 2.5) vs. `thinkingLevel` + `thoughtSignature` obrigatório multi-turn (Gemini 3/4). |
| Function Calling / Parallel Calls | **Nativo** | `functionCall` / `functionResponse` com `args` já parseado como JSON object. |
| Structured Outputs (`responseSchema` / `responseJsonSchema`) | **Runtime + Modelo** | Constrained decoding nativo com suporte a `anyOf` e `$ref`. |
| Multimodal Input (Image, Audio, Video, PDF) | **Nativo** | Diferencial forte: entende **vídeo com áudio** e **áudio nativo** diretamente em `generateContent` via `inlineData` ou `fileData`. |
| Image / Audio Output | **Condicionado à versão do modelo** | `responseModalities: ["TEXT", "IMAGE"]` ou `["AUDIO"]` em modelos específicos. |
| Grounding with Google Search / URL Context / Code Execution | **Fornecido pela API/Runtime** | Habilitados em `tools[]` (`googleSearch`, `urlContext`, `codeExecution`); retornam `groundingMetadata` / `executableCode`. |
| Context Caching | **Fornecido pelo runtime (explícito + implícito)** | Tanto cache explícito via recurso `cachedContents` quanto cache implícito automático. |
| Token Counting | **Fornecido pela API** | Endpoint dedicado `:countTokens`. |
| MCP (Model Context Protocol) | **Fornecido por ferramentas externas / SDK** | Suporte via integração cliente no `google-genai` SDK (não via servidor MCP remoto gerenciado no mesmo formato da OpenAI Responses). |

---

## 4. Documentos e Schemas Relacionados

- Protocolo `generateContent`: `protocols/gemini/generate-content.md`
- Thinking & Multimodalidade: `protocols/gemini/thinking-and-multimodal.md`
- Streaming SSE: `protocols/gemini/streaming-sse.md`
- `.proto` oficiais preservados: `schemas/official/gemini/` (`MANIFEST.json`)
- Schemas derivados: `schemas/derived/gemini/*.schema.json` e `schemas/derived/gemini/models.py`
