# Qwen — DashScope Native API (`/api/v1/services/aigc/...`)

**Fontes oficiais:** `schemas/official/qwen/generation.py`, `multimodal_conversation.py`, `dashscope_response.py`, `env.py` (`dashscope-sdk-python` `v2.1.6`, commit `4380f0ce`) e Alibaba Cloud Model Studio Docs.

---

## 1. Contrato HTTP e Endpoints Regionais

As chaves (`DASHSCOPE_API_KEY`) são **vinculadas à região** — usar a chave da região errada retorna `401 InvalidApiKey`.

| Região | Base URL Nativa | Base URL Compatível OpenAI |
| :--- | :--- | :--- |
| **Singapura (Internacional)** | `https://dashscope-intl.aliyuncs.com/api/v1` (ou `https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1`) | `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` |
| **Pequim (China)** | `https://dashscope.aliyuncs.com/api/v1` (ou `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/api/v1`) | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| **Virgínia (EUA)** | `https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/api/v1` | `https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/compatible-mode/v1` |

- **Text Generation:** `POST /api/v1/services/aigc/text-generation/generation`
- **Multimodal Generation (VL / Audio / Omni):** `POST /api/v1/services/aigc/multimodal-generation/generation`
- **Autenticação:** `Authorization: Bearer <DASHSCOPE_API_KEY>`
- **Header de streaming nativo:** `X-DashScope-SSE: enable`
- **Header de tarefas assíncronas (imagem/vídeo/batch):** `X-DashScope-Async: enable` (retorna `output.task_id`, consultado em `GET /api/v1/tasks/{task_id}`).

---

## 2. Estrutura de Request e Response

A API nativa organiza o body em **3 blocos top-level**: `model`, `input` e `parameters`.

- `input.messages[]`: roles `system`, `user`, `assistant`, `tool`.
- `parameters.result_format`:
  - `"message"` (recomendado): retorna `output.choices[0].message` (`role`, `content`, `reasoning_content?`, `tool_calls?`) e `output.choices[0].finish_reason`.
  - `"text"` (legado): retorna `output.text` e `output.finish_reason`.
- `parameters.enable_thinking` (`bool`) + `parameters.thinking_budget` (`int`): ativa raciocínio híbrido e define teto de tokens de pensamento.
- **Formato de erro nativo (plano, sem wrapper `error:`):**
  ```json
  { "code": "InvalidParameter", "message": "...", "request_id": "..." }
  ```
  *(Atenção: este envelope é diferente do modo `/compatible-mode/v1`, que usa `{"error": {...}}`.)*
