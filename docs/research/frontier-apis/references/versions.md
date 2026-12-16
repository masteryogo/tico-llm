# Registro de Versões, SDKs e Depreciações

Data de referência: **2026-12-15**.

---

## 1. Matriz de Versões Atuais

| Laboratório | Protocolo / API Principal | Versão Atual da API | Versão / Header de Versionamento | SDK Python Oficial | Commit / Tag Verificado |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **OpenAI** | Responses API & Chat Completions | `/v1` | Path `/v1` (sem header obrigatório de data) | `openai` `v3.9.0` | `openai-openapi` HEAD `840890ea` / `openai-python` `v3.9.0` |
| **Anthropic** | Messages API | `/v1/messages` | Header obrigatório `anthropic-version: 2026-10-21` (legado `2023-06-01`); betas via `anthropic-beta` | `anthropic` `v2.9.0` | `anthropic-sdk-python` `v2.9.0` (HEAD `4bc3abba`) |
| **Google Gemini** | Generative Language API | `v1beta` (features completas) / `v1` (GA) | Path `/v1beta/...` ou `/v1/...` | `google-genai` `v3.9.0` | `googleapis` HEAD `33303189` / `python-genai` `v3.9.0` |
| **Qwen (DashScope)** | Native DashScope + Compatíveis (OpenAI / Anthropic) | `/api/v1`, `/compatible-mode/v1`, `/apps/anthropic/v1` | Path + domínio regional (`dashscope-intl`, `dashscope`, `*.maas.aliyuncs.com`) | `dashscope` `v2.1.6` | `dashscope-sdk-python` `v2.1.6` (HEAD `4380f0ce`) |

---

## 2. Depreciações e Mudanças Críticas de Contrato

### OpenAI
- **Assistants API (`/v1/assistants`, `/v1/threads`)**: Substituída progressivamente pela **Responses API (`/v1/responses`)** para fluxos stateful, ferramentas hospedadas e MCP remoto.
- **Legacy Completions (`/v1/completions`)**: Legado; mantido apenas para modelos antigos.
- **Chat Completions `functions` / `function_call`**: Deprecated em favor de `tools` e `tool_choice`.
- **Chat Completions `max_tokens`**: Substituído por `max_completion_tokens` em modelos de raciocínio (o-series e gerações recentes), onde `max_tokens` pode retornar `400`.
- **Chat Completions `role: "system"`**: Coexiste com `role: "developer"` em modelos mais recentes; `developer` tem precedência semântica documentada sobre `user`.

### Anthropic
- **`anthropic-version: 2023-06-01` → `2026-10-21`**: Versão `2026-10-21` é o padrão dos SDKs v2.x; `2023-06-01` ainda é aceita para compatibilidade retroativa.
- **Legacy Text Completions (`/v1/complete`)**: Deprecated; usar `/v1/messages`.
- **Autenticação**: SDKs v2.0+ enviam `Authorization: Bearer <key>` por padrão; `x-api-key` continua suportado.
- **Thinking manual vs. adaptativo**: `thinking: {"type": "enabled", "budget_tokens": N}` (extended thinking) coexiste com `thinking: {"type": "adaptive", ...}` + esforço em modelos mais novos.
- **Restrição multi-turn**: Blocos `thinking` e `redacted_thinking` do último turno do assistente devem ser reenviados intactos (incluindo `signature` / `data`), sob pena de `400 invalid_request_error`.

### Google DeepMind / Gemini
- **SDK legado `google-generativeai`**: Substituído oficialmente por `google-genai` (`googleapis/python-genai`).
- **`thinkingBudget` vs. `thinkingLevel`**: Em Gemini 2.5 usa-se `thinkingBudget` (inteiro); em gerações mais novas (Gemini 3/4) usa-se `thinkingLevel` (`LOW`, `MEDIUM`, `HIGH`, etc.), podendo `thinkingBudget` gerar `INVALID_ARGUMENT`.
- **`thoughtSignature` obrigatório em multi-turn / function calling**: Nas séries Gemini 3/4, omitir `thoughtSignature` retornado pelo modelo em turnos subsequentes (especialmente com `functionCall`) resulta em `400 Bad Request`.
- **Campos `responseSchema` vs. `responseJsonSchema`**: `responseSchema` usa subset OpenAPI 3.0 (tipos em `UPPERCASE` como `OBJECT`, `STRING`); `responseJsonSchema` aceita JSON Schema padrão mais rico (`anyOf`, `$ref`, etc.).

### Qwen / Alibaba Cloud Model Studio (DashScope)
- **Endpoints legados vs. Workspace MaaS**: Domínios regionais legados (`dashscope-intl.aliyuncs.com`, `dashscope.aliyuncs.com`) coexistem com domínios por workspace (`{WorkspaceId}.{region}.maas.aliyuncs.com`).
- **`result_format: "text"` vs. `"message"` (DashScope Native)**: `result_format="message"` é o formato recomendado para compatibilidade estruturada com `choices[].message`; `"text"` é formato legado.
- **Thinking no modo compatível**: `enable_thinking` e `thinking_budget` exigem `extra_body` no SDK OpenAI (não são campos padrão OpenAI), e o raciocínio retorna em `delta.reasoning_content` / `message.reasoning_content`. Em Batch Inference JSONL, vão no nível raiz do body.
- **Limitação de compatibilidade**: Nem todos os parâmetros da OpenAI Responses API ou Anthropic Beta headers têm paridade 1:1 no Model Studio; desvios são detalhados em `protocols/qwen/`.
