# Qwen (Alibaba Cloud Model Studio / DashScope) — Mapeamento Técnico Completo

**Data de consulta:** 2026-12-15  
**Fontes oficiais:** `schemas/official/qwen/*.py` (`dashscope-sdk-python` `v2.1.6`, commit `4380f0ce`), Alibaba Cloud Model Studio Docs, Qwen Official Docs.

---

## 1. Visão Geral, Autenticação e Multi-Protocolo

O ecossistema Qwen no **Alibaba Cloud Model Studio (DashScope)** expõe **3 protocolos distintos** sobre os mesmos modelos hospedados:
1. **DashScope Native API (`/api/v1/services/aigc/...`)**: Acesso integral a parâmetros nativos, multimodalidade avançada e tarefas assíncronas (`X-DashScope-Async: enable`).
2. **OpenAI-Compatible Mode (`/compatible-mode/v1`)**: Chat Completions, Responses API, Embeddings, Files e Batch com extensões proprietárias Qwen (`enable_thinking`, `thinking_budget`, `reasoning_content`, `enable_search`).
3. **Anthropic-Compatible Mode (`/apps/anthropic/v1/messages`)**: Compatibilidade com clientes Messages API.

- **Autenticação:** `Authorization: Bearer <DASHSCOPE_API_KEY>` (chaves são isoladas por região: Singapura, Pequim, Virgínia).

---

## 2. Catálogo de Endpoints Relevantes

| Domínio | Endpoint (Native / Compatible) | Método | Observações |
| :--- | :--- | :--- | :--- |
| **Text Generation (Native)** | `/api/v1/services/aigc/text-generation/generation` | `POST` | Streaming via header `X-DashScope-SSE: enable`. |
| **Chat Completions (Compat)** | `/compatible-mode/v1/chat/completions` | `POST` | Aceita extensões `enable_thinking`, `thinking_budget`, `enable_search`. |
| **Responses API (Compat)** | `/compatible-mode/v1/responses` | `POST` | Compatibilidade com OpenAI Responses API no Model Studio. |
| **Messages API (Anthropic)** | `/apps/anthropic/v1/messages` | `POST` | Compatibilidade com clientes Anthropic Messages. |
| **Multimodal (VL / Audio / Omni)** | `/api/v1/services/aigc/multimodal-generation/generation` | `POST` | Suporta `qwen-vl-*`, `qwen-audio-*`, `qwen-omni-*` (imagem, áudio, vídeo). |
| **Embeddings** | `/compatible-mode/v1/embeddings` ou `/api/v1/services/embeddings/text-embedding/text-embedding` | `POST` | Embeddings de texto e multimodais (`multimodal-embedding`). |
| **Image Generation** | `/api/v1/services/aigc/text2image/image-synthesis` | `POST` (Async) | Família Wanx / Qwen-Image (`GET /api/v1/tasks/{task_id}`). |
| **Video Generation** | `/api/v1/services/aigc/video-generation/video-synthesis` | `POST` (Async) | Família Wan (`wan2.*`) via polling de task assíncrona. |
| **Audio ASR / TTS** | `/api/v1/services/audio/asr/transcription`, CosyVoice / Qwen-TTS | `POST` / `WS` | Transcrição batch/realtime e síntese de voz. |
| **Files & Batch** | `/compatible-mode/v1/files`, `/compatible-mode/v1/batches` | `POST` / `GET` | JSONL assíncrono; `enable_thinking` vai no nível raiz do body no Batch. |
| **Fine-tuning** | `/api/v1/fine-tunes` (e Console Model Studio) | `POST` / `GET` | SFT / LoRA gerenciado para modelos Qwen. |
| **Tokenization** | `/api/v1/tokenizer` | `POST` | Contagem oficial de tokens para modelos Qwen. |

---

## 3. Mapeamento de Capacidades (Nativo vs. API/Runtime vs. Externo)

| Capacidade | Classificação | Detalhes |
| :--- | :--- | :--- |
| Text / Chat / Streaming | **Nativo** | Disponível na nuvem (DashScope) e em pesos abertos (Qwen2.5 / Qwen3 / Qwen4 via `llama.cpp`, `vLLM`, `SGLang`). |
| Hybrid Thinking (`enable_thinking`, `thinking_budget`) | **Condicionado à versão do modelo** | Modelos híbridos (Qwen3 / Qwen4) alternam modo thinking/non-thinking; em runtimes locais aparece como blocos `<think>...</think>` ou `reasoning_content`. |
| Function Calling / Parallel Tools | **Nativo** | Suporte nativo no chat template Qwen (formato Hermes/Qwen tool tags em local, `tool_calls` em API). |
| Structured Outputs (`json_object`, `json_schema`) | **Runtime + Modelo** | Suportado no Model Studio e em motores locais via grammar/GBNF. |
| Vision / Audio / Video Understanding | **Condicionado à família do modelo** | `qwen-vl-*` (imagem/vídeo), `qwen-audio-*` (áudio), `qwen-omni-*` (áudio+vídeo+texto entrada e áudio+texto saída). |
| Web Search (`enable_search`) | **Fornecido pela API/Runtime** | Exclusivo da plataforma Model Studio; não existe nos pesos locais. |
| Context Caching | **Fornecido pelo runtime** | Implícito em prompts longos no Model Studio. |
| Token Counting | **Fornecido pela API** | Endpoint `/api/v1/tokenizer` (e tokenizador HuggingFace local disponível publicamente). |

---

## 4. Documentos e Schemas Relacionados

- Protocolo DashScope Nativo: `protocols/qwen/dashscope-native.md`
- Modos Compatíveis OpenAI & Anthropic: `protocols/qwen/openai-and-anthropic-compat.md`
- Streaming SSE: `protocols/qwen/streaming-sse.md`
- Entidades oficiais do SDK: `schemas/official/qwen/` (`MANIFEST.json`)
- Schemas derivados: `schemas/derived/qwen/*.schema.json` e `schemas/derived/qwen/models.py`
