# Anthropic — Mapeamento Técnico Completo

**Data de consulta:** 2026-12-15  
**Fontes oficiais:** `schemas/official/anthropic/*.py` (`anthropic-sdk-python` `v2.9.0`, commit `4bc3abba`), `anthropic-sdk-typescript` (commit `515aeb40`), Anthropic API Docs (`anthropic-version: 2026-10-21`).

---

## 1. Visão Geral, Autenticação e Headers

- **Base URL:** `https://api.anthropic.com`
- **Autenticação:** `Authorization: Bearer <ANTHROPIC_API_KEY>` (padrão SDKs v2.x) ou `x-api-key: <ANTHROPIC_API_KEY>`
- **Header obrigatório:** `anthropic-version: 2026-10-21` (legado `2023-06-01`)
- **Header beta:** `anthropic-beta` (lista separada por vírgula)
- **Paginação:** Cursor-based (`limit`, `after_id`, `before_id`), retornando `data[]`, `has_more`, `first_id`, `last_id`.
- **Rate Limits:** Headers `anthropic-ratelimit-requests-*`, `anthropic-ratelimit-input-tokens-*`, `anthropic-ratelimit-output-tokens-*`, `retry-after`.

---

## 2. Catálogo de Endpoints Relevantes

| Domínio | Endpoint | Método | Status / Observações |
| :--- | :--- | :--- | :--- |
| **Messages (Primário)** | `/v1/messages` | `POST` | Geração de texto, multimodal (imagem/PDF), thinking, tool use e streaming SSE. |
| **Token Counting** | `/v1/messages/count_tokens` | `POST` | Contagem oficial de `input_tokens` antes de chamar `/v1/messages` (suporta tools, system, imagens, PDFs, thinking). |
| **Message Batches** | `/v1/messages/batches`, `/{id}`, `/{id}/results`, `/{id}/cancel` | `POST` / `GET` | Processamento assíncrono em lote (JSONL results, 50% desconto). |
| **Models** | `/v1/models`, `/v1/models/{model_id}` | `GET` | Listagem e metadados (`id`, `display_name`, `created_at`). |
| **Files API** | `/v1/files`, `/v1/files/{file_id}` | `POST` / `GET` / `DELETE` | Upload de arquivos referenciáveis por `file_id` (requer beta header conforme versão). |
| **Embeddings / Audio / Image Gen / Video** | — | — | **Não oferecidos nativamente** pela API Anthropic (embeddings delegados a parceiros como Voyage AI). |

---

## 3. Mapeamento de Capacidades (Nativo vs. API/Runtime vs. Externo)

| Capacidade | Classificação | Detalhes |
| :--- | :--- | :--- |
| Text / Chat / Streaming SSE | **Nativo** | Blocos tipados (`content[]`), eventos SSE nomeados. |
| Extended / Adaptive Thinking | **Condicionado à versão do modelo** | `thinking` (`enabled`, `adaptive`, `between_tools`, `disabled`) com `signature` e `redacted_thinking`. |
| Tool Use / Parallel Tools | **Nativo** | `tool_use` / `tool_result` com `input` já parseado como JSON object; `strict` suportado em versões recentes. |
| Structured Outputs | **Runtime + Modelo** | Suportado via `output_config.format` (JSON Schema) ou via tool use forçado (`tool_choice: {type: "tool"}`). |
| Prompt Caching | **Fornecido pelo runtime (explícito)** | Breakpoints `cache_control: {type: "ephemeral", ttl?}` (5m ou 1h). |
| Image & PDF Document Understanding | **Nativo (condicionado ao modelo)** | Blocos `image` (`base64`, `url`, `file`) e `document` (PDF nativo com citações). |
| Audio / Video Understanding | **Não suportado** | Sem input nativo de áudio ou vídeo na Messages API. |
| Image / Audio / Video Generation | **Não suportado** | Fora do escopo da API Anthropic. |
| Server Tools (Web Search, Web Fetch, Code Execution) | **Fornecido pela API/Runtime** | Executados no servidor (`server_tool_use`, `web_search_tool_result`, `code_execution_tool_result`). |
| MCP (Model Context Protocol) | **Fornecido pela API/Runtime (beta)** | Connector MCP remoto via `mcp_servers` + header `anthropic-beta` ou via clientes MCP externos. |
| Token Counting | **Fornecido pela API** | Endpoint gratuito dedicado `POST /v1/messages/count_tokens`. |
| Fine-tuning | **Não suportado na API pública direta** | Disponível apenas em programas/parceiros específicos (ex.: AWS Bedrock). |

---

## 4. Documentos e Schemas Relacionados

- Protocolo Messages: `protocols/anthropic/messages-api.md`
- Thinking & Prompt Caching: `protocols/anthropic/thinking-and-caching.md`
- Streaming SSE: `protocols/anthropic/streaming-sse.md`
- Tipos oficiais preservados: `schemas/official/anthropic/` (`MANIFEST.json`)
- Schemas derivados: `schemas/derived/anthropic/*.schema.json` e `schemas/derived/anthropic/models.py`
