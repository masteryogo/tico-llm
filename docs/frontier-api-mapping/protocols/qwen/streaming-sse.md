# Qwen — Streaming SSE (DashScope Native vs. Compatible Mode)

**Fontes oficiais:** `schemas/official/qwen/generation.py`, `dashscope_response.py` e Alibaba Cloud Model Studio Docs.

---

## 1. DashScope Native SSE (`X-DashScope-SSE: enable`)

- **Ativação:** Header HTTP `X-DashScope-SSE: enable` (não é um campo `stream: true` no JSON body!).
- **Formato SSE:**
  ```text
  id:1
  event:result
  :HTTP_STATUS/200
  data:{"output":{"choices":[{"finish_reason":"null","message":{"content":"Ola","role":"assistant"}}]},"usage":{"input_tokens":12,"output_tokens":1,"total_tokens":13},"request_id":"..."}
  ```
- **Armadilha crítica (`incremental_output`):**
  - Se `parameters.incremental_output` for `false` (default histórico!), cada evento SSE envia o **texto acumulado completo** desde o início, e não apenas o delta!
  - Sempre defina `"incremental_output": true` para receber deltas reais.
  - Note também que `finish_reason` nos chunks intermediários pode vir como a **string literal `"null"`** (não JSON `null`) em algumas versões da API nativa!
- **Eventos de erro mid-stream:** `event:error` seguido de `data:{"code":"...","message":"...","request_id":"..."}`.

---

## 2. OpenAI-Compatible SSE (`/compatible-mode/v1/chat/completions`, `stream: true`)

- Segue o formato SSE do OpenAI Chat Completions (`data: {...}\n\n` encerrado por `data: [DONE]\n\n`).
- **Extensão de raciocínio:** Quando `enable_thinking: true`, os chunks iniciais trazem `choices[0].delta.reasoning_content` (com `delta.content: null` ou `""`), e só após a conclusão do raciocínio começam os chunks com `delta.content`.
- **Usage:** Requer `"stream_options": {"include_usage": true}` para receber `usage` no chunk final (incluindo `completion_tokens_details.reasoning_tokens` quando disponível).
