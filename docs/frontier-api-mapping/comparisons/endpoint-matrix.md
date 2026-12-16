# Matriz Comparativa de Endpoints

Referência consolidada em **2026-12-15** com base nos contratos oficiais preservados em `schemas/official/`.

| Capacidade / Domínio | OpenAI (`/v1`) | Anthropic (`/v1`) | Google Gemini (`v1beta` / `v1`) | Qwen / DashScope |
| :--- | :--- | :--- | :--- | :--- |
| **Chat / Messages Primário** | `POST /v1/responses` (primário) e `POST /v1/chat/completions` (estável) | `POST /v1/messages` | `POST /v1beta/models/{model}:generateContent` | `POST /api/v1/services/aigc/text-generation/generation` (nativo), `/compatible-mode/v1/chat/completions`, `/compatible-mode/v1/responses`, `/apps/anthropic/v1/messages` |
| **Streaming SSE** | `stream: true` no mesmo endpoint | `stream: true` no mesmo endpoint | Endpoint separado `:streamGenerateContent?alt=sse` | Header `X-DashScope-SSE: enable` (nativo) ou `stream: true` (modos compatíveis) |
| **Token Counting** | `POST /v1/responses/input_tokens` | `POST /v1/messages/count_tokens` | `POST /v1beta/models/{model}:countTokens` | `POST /api/v1/tokenizer` |
| **Embeddings** | `POST /v1/embeddings` | Não suportado | `POST /v1beta/models/{model}:embedContent` e `:batchEmbedContents` | `POST /compatible-mode/v1/embeddings` e `/api/v1/services/embeddings/...` |
| **Image Generation** | `POST /v1/images/generations`, `/edits` | Não suportado | `generateContent` (`responseModalities: ["IMAGE"]`) ou Imagen `:predict` | `POST /api/v1/services/aigc/text2image/image-synthesis` (async) |
| **Audio STT / TTS** | `POST /v1/audio/transcriptions`, `/translations`, `/speech` | Não suportado | Áudio nativo em `generateContent` + Live API (`BidiGenerateContent`) | `/api/v1/services/audio/asr/transcription`, CosyVoice / Qwen-TTS |
| **Video Generation** | `POST /v1/videos` | Não suportado | Veo `:predictLongRunning` | `/api/v1/services/aigc/video-generation/video-synthesis` (async) |
| **Files API** | `POST /v1/files`, `GET /v1/files/{id}` | `POST /v1/files` (beta header) | `POST /upload/v1beta/files`, `GET /v1beta/files/{name}` | `POST /compatible-mode/v1/files` |
| **Batch Processing** | `POST /v1/batches` (JSONL) | `POST /v1/messages/batches` | `POST /v1beta/models/{model}:batchGenerateContent` | `POST /compatible-mode/v1/batches` (JSONL) |
| **Context / Prompt Caching** | Automático no runtime (`cached_tokens`) | Explícito inline (`cache_control`) | Recurso dedicado `POST /v1beta/cachedContents` + implícito | Implícito no Model Studio (+ marcações específicas por modelo) |
| **Models Listing & Metadata** | `GET /v1/models`, `/v1/models/{id}` (sem context window) | `GET /v1/models`, `/v1/models/{id}` | `GET /v1beta/models` (**com `inputTokenLimit`, `outputTokenLimit`, `supportedGenerationMethods`**) | `GET /compatible-mode/v1/models` |
| **Fine-tuning** | `POST /v1/fine_tuning/jobs` | Não suportado na API pública direta | Vertex AI / Tuning API específica | `POST /api/v1/fine-tunes` / Model Studio |
| **Autenticação** | `Authorization: Bearer` | `Authorization: Bearer` ou `x-api-key` + `anthropic-version` obrigatório | `x-goog-api-key` ou `?key=` | `Authorization: Bearer` (isolada por região!) |
