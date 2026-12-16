# OpenAI — Mapeamento Técnico Completo

**Data de consulta:** 2026-12-15  
**Fontes oficiais:** `schemas/official/openai/openapi.yaml` (OpenAPI 3.1.0, spec `2.3.0`, commit `840890ea`, 264 paths), `openai/openai-python` (`v3.9.0`).

---

## 1. Visão Geral, Autenticação e Headers

- **Base URL:** `https://api.openai.com/v1`
- **Autenticação:** `Authorization: Bearer <OPENAI_API_KEY>`
- **Headers opcionais:** `OpenAI-Organization`, `OpenAI-Project`, `OpenAI-Beta` (apenas endpoints beta legados)
- **Paginação:** Cursor-based (`limit`, `after`, `before`, `order: "asc" | "desc"`), retornando `has_more`, `first_id`, `last_id`.
- **Limites documentados:** Rate limits por tier (RPM, TPM, TPD, batch queue limit), headers de resposta `x-ratelimit-limit-requests`, `x-ratelimit-remaining-tokens`, `x-request-id`.

---

## 2. Catálogo de Endpoints Relevantes

| Domínio | Endpoint | Método | Status / Observações |
| :--- | :--- | :--- | :--- |
| **Responses (Primário)** | `/v1/responses` | `POST` | Recomendado para agentes, reasoning, hosted tools e MCP. |
| **Responses (Gestão)** | `/v1/responses/{response_id}` | `GET` / `DELETE` | Recupera ou remove resposta armazenada. |
| **Responses (Cancel)** | `/v1/responses/{response_id}/cancel` | `POST` | Cancela resposta em `background: true`. |
| **Responses (Tokens)** | `/v1/responses/input_tokens` | `POST` | Contagem oficial de tokens de entrada. |
| **Responses (Compact)** | `/v1/responses/compact` | `POST` | Compactação de histórico de conversa. |
| **Conversations** | `/v1/conversations`, `/v1/conversations/{id}/items` | `POST` / `GET` / `DELETE` | Estado persistente de conversas para Responses API. |
| **Chat Completions** | `/v1/chat/completions` | `POST` | Estável, amplamente adotado como padrão de facto. |
| **Embeddings** | `/v1/embeddings` | `POST` | Suporta `encoding_format` (`float`, `base64`) e `dimensions`. |
| **Images** | `/v1/images/generations`, `/edits`, `/variations` | `POST` | Geração e edição de imagens (`gpt-image-*`, `dall-e-*`). |
| **Audio Speech (TTS)** | `/v1/audio/speech` | `POST` | Retorna binário de áudio (`mp3`, `opus`, `aac`, `flac`, `wav`, `pcm`). |
| **Audio STT** | `/v1/audio/transcriptions`, `/v1/audio/translations` | `POST` (`multipart/form-data`) | Transcrição (`whisper-1`, `gpt-4o-transcribe`) com timestamps/diarização. |
| **Realtime (Audio/WS)** | `/v1/realtime/sessions`, `/v1/realtime/calls` | `POST` + WebSocket/WebRTC | Baixa latência voz-para-voz. |
| **Videos** | `/v1/videos`, `/v1/videos/{video_id}` | `POST` / `GET` | Geração/edição assíncrona de vídeo. |
| **Files** | `/v1/files`, `/v1/files/{file_id}`, `/content` | `POST` / `GET` / `DELETE` | Upload para Batch, Fine-tuning, Assistants/Responses (`purpose`). |
| **Batch** | `/v1/batches`, `/v1/batches/{batch_id}/cancel` | `POST` / `GET` | Processamento assíncrono em 24h com JSONL (50% desconto). |
| **Models** | `/v1/models`, `/v1/models/{model}` | `GET` / `DELETE` | Listagem e metadados básicos (não inclui context window oficial na resposta). |
| **Fine-tuning** | `/v1/fine_tuning/jobs` | `POST` / `GET` | SFT, DPO e Reinforcement Fine-Tuning (graders). |
| **Moderations** | `/v1/moderations` | `POST` | Classificação de segurança (texto e multimodal). |

---

## 3. Mapeamento de Capacidades (Nativo vs. API/Runtime vs. Externo)

| Capacidade | Classificação | Detalhes |
| :--- | :--- | :--- |
| Text / Chat / Streaming | **Nativo** | Suportado em Chat Completions e Responses API. |
| Structured Outputs (`json_schema` strict) | **Runtime + Modelo** | Constrained decoding no runtime para modelos compatíveis (`gpt-4o`, `gpt-4.1`, `gpt-5*`, o-series). |
| Reasoning (`reasoning.effort` / `summary`) | **Condicionado à versão do modelo** | Nativos em o-series e modelos reasoning modernos; `summary` e `encrypted_content` apenas na Responses API. |
| Prompt Caching | **Fornecido pelo runtime (automático)** | Ativado automaticamente para prefixos >= 1024 tokens; reportado em `cached_tokens` (sem marcação manual obrigatória, opcional `prompt_cache_key`). |
| Vision (Image Understanding) | **Condicionado à versão do modelo** | Via `image_url` (URL ou data URI base64) ou `input_image` (Responses). |
| Audio Input / Output no Chat | **Condicionado à versão do modelo** | Modelos `*-audio-preview` / Realtime; modelos texto-only exigem endpoints `/audio/*`. |
| Video Understanding | **Não suportado diretamente em Chat/Responses texto** | Requer extração de frames pelo cliente (ou endpoints específicos de vídeo conforme disponibilidade de modelo). |
| Function Calling / Parallel Tools | **Nativo** | Suporte nativo com `strict: true` opcional. |
| Web Search / File Search / Code Interpreter | **Fornecido pela API/Runtime (Hosted Tools)** | Executados na infraestrutura OpenAI dentro da Responses API. |
| MCP (Model Context Protocol) | **Fornecido pela API/Runtime (Remote MCP)** | Responses API conecta diretamente a servidores MCP remotos (Streamable HTTP / SSE). |
| Token Counting | **Fornecido pela API** | Endpoint dedicado `POST /v1/responses/input_tokens` (além de `tiktoken` local). |

---

## 4. Documentos e Schemas Relacionados

- Protocolo Chat Completions: `protocols/openai/chat-completions.md`
- Protocolo Responses API: `protocols/openai/responses-api.md`
- Protocolo Streaming SSE: `protocols/openai/streaming-sse.md`
- Schema oficial integral: `schemas/official/openai/openapi.yaml` (`MANIFEST.json`)
- Schemas derivados: `schemas/derived/openai/*.schema.json` e `schemas/derived/openai/models.py`
