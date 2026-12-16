# Fontes Oficiais Consultadas

Data de consulta consolidada: **2026-12-15**.

Todas as afirmações técnicas, schemas e exemplos deste catálogo referenciam fontes oficiais verificadas abaixo. Nenhum contrato foi inferido de documentação comunitária sem marcação explícita.

---

## 1. OpenAI

| Fonte | URL Original | Tipo | Versão / Commit | Status | Licença | Observações de Estabilidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| OpenAI OpenAPI Specification | `https://github.com/openai/openai-openapi` | OpenAPI 3.1 (`openapi.yaml`) | HEAD `840890ea660bc83af36a09a2193e6acd68179f1b` (tags até `2.0.0`) | Oficial | MIT | Gerada automaticamente do código interno da OpenAI; cobre `/v1/responses`, `/v1/chat/completions`, `/v1/embeddings`, `/v1/audio/*`, `/v1/images/*`, `/v1/files`, `/v1/batches`, `/v1/models`, `/v1/fine_tuning/*`. |
| OpenAI Python SDK | `https://github.com/openai/openai-python` | SDK Oficial (Pydantic v2 / TypedDict) | Tag `v3.9.0` / HEAD `5e953c8687c0d5702357f49367e207853f74d648` | Oficial | Apache-2.0 | Gerado via Stainless a partir da OpenAPI oficial; referência para tipos de streaming da Responses API e Chat Completions. |
| OpenAI API Documentation | `https://platform.openai.com/docs/api-reference` | Documentação Oficial | API `/v1` (2026) | Oficial | Proprietária (docs) | Responses API (`/v1/responses`) é a interface recomendada para novos fluxos agênticos, reasoning e MCP; Chat Completions (`/v1/chat/completions`) permanece estável e suportada. |

---

## 2. Anthropic

| Fonte | URL Original | Tipo | Versão / Commit | Status | Licença | Observações de Estabilidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Anthropic Python SDK | `https://github.com/anthropics/anthropic-sdk-python` | SDK Oficial (Pydantic v2 / TypedDict, Stainless) | Tag `v2.9.0` / HEAD `4bc3abba437360599a7e86dd275b05ab2ab59980` | Oficial | MIT | Anthropic não publica um arquivo OpenAPI standalone oficial; os tipos gerados via Stainless no SDK oficial são a fonte canônica de contratos. |
| Anthropic TypeScript SDK | `https://github.com/anthropics/anthropic-sdk-typescript` | SDK Oficial (TypeScript types, Stainless) | HEAD `515aeb400c76a377f029acd89ba899b0eb69f352` | Oficial | MIT | Espelha os mesmos contratos Stainless em TypeScript; útil para validação cruzada de uniões discriminadas. |
| Anthropic API Documentation | `https://docs.anthropic.com/en/api` (`https://platform.claude.com/docs`) | Documentação Oficial | `anthropic-version: 2026-10-21` (legado `2023-06-01`) | Oficial | Proprietária (docs) | Recursos beta exigem header `anthropic-beta` explícito (ex.: `interleaved-thinking-2025-05-14`, `files-api-2025-04-14`, `mcp-client-2025-04-04`). |

---

## 3. Google DeepMind / Gemini

| Fonte | URL Original | Tipo | Versão / Commit | Status | Licença | Observações de Estabilidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Google APIs Protobuf (`generativelanguage`) | `https://github.com/googleapis/googleapis/tree/master/google/ai/generativelanguage` | Protocol Buffers (`.proto` IDL) | HEAD `33303189ec9ea268e54e0bf1cf86fa933ebfc394` (`v1beta` e `v1`) | Oficial | Apache-2.0 | Fonte canônica de todos os tipos REST/gRPC do Gemini API (`generative_service.proto`, `content.proto`, `model_service.proto`, `cache_service.proto`, `file_service.proto`, `safety.proto`). |
| Google GenAI Python SDK | `https://github.com/googleapis/python-genai` | SDK Oficial (Pydantic v2) | Tag `v3.9.0` / HEAD `db47352a07c73da1184d4ef919a6b97e29e532df` | Oficial | Apache-2.0 | Substituto oficial do legado `google-generativeai`; cobre Gemini Developer API (`v1beta`/`v1`) e Vertex AI. |
| Gemini API Discovery / OpenAPI | `https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta` e `OPENAPI3_0` | Discovery Document / OpenAPI 3.0 | `v1beta` / `v1` | Oficial | Proprietária (endpoint requer API key) | Gerado dinamicamente a partir dos `.proto` oficiais; requer `key=<API_KEY>`, portanto os `.proto` públicos do `googleapis` foram preservados como fonte oficial offline. |
| Gemini API Documentation | `https://ai.google.dev/api` | Documentação Oficial | `v1beta` (recursos mais novos) e `v1` (GA) | Oficial | Proprietária (docs) | `v1beta` expõe recursos mais recentes (ex.: `thinkingConfig`, `thoughtSignature`, `cachedContents`, `responseJsonSchema`). |

---

## 4. Qwen (Alibaba Cloud Model Studio / DashScope)

| Fonte | URL Original | Tipo | Versão / Commit | Status | Licença | Observações de Estabilidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| DashScope Python SDK | `https://github.com/dashscope/dashscope-sdk-python` | SDK Oficial Python | Tag `v2.1.6` / HEAD `4380f0cee000824fd1ac83af47d53ad02cab2e31` | Oficial | Apache-2.0 | SDK nativo oficial para endpoints `/api/v1/services/aigc/*`, multimodal, áudio, vídeo e tarefas assíncronas. |
| Alibaba Cloud Model Studio Docs | `https://www.alibabacloud.com/help/model-studio/` | Documentação Oficial | DashScope `/api/v1`, `/compatible-mode/v1`, `/apps/anthropic/v1/messages` | Oficial | Proprietária (docs) | Documenta endpoints regionais (Singapura/Internacional, Pequim/China, Virgínia/EUA) e extensões Qwen (`enable_thinking`, `thinking_budget`, `reasoning_content`). |
| Qwen Documentation | `https://qwen.readthedocs.io/` | Documentação Oficial (Qwen Team) | Qwen2.5 / Qwen3 / Qwen4 | Oficial | Apache-2.0 | Referência de capacidades nativas dos modelos open-weight (chat templates, tool calling, `<think>` blocks, visão/áudio). |

---

## Notas sobre classificação de fontes

- **Oficial:** Publicado diretamente pelo laboratório em repositório oficial ou documentação oficial.
- **Derivado:** Contrato JSON Schema / Pydantic v2 extraído e normalizado neste projeto a partir dos arquivos oficiais acima, sempre marcado com `x-source-metadata.nature = "derived"`.
- **Comunitário:** Não utilizado como fonte primária de contrato neste catálogo.
