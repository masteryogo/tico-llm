# OpenAI — Streaming SSE (Chat Completions vs. Responses API)

**Fonte oficial:** `schemas/official/openai/openapi.yaml` (OpenAPI 3.1.0, spec `2.3.0`) e `openai/openai-python` (`v3.9.0`).

A OpenAI possui **dois protocolos SSE distintos** que não devem ser confundidos em adapters.

---

## 1. Chat Completions Streaming (`POST /v1/chat/completions`, `stream: true`)

- **Formato SSE:** Apenas linhas `data: <json>\n\n` (sem campo `event:` nomeado).
- **Sentinela de encerramento:** `data: [DONE]\n\n` (string literal, não JSON).
- **Objeto de cada chunk:** `object: "chat.completion.chunk"`.
- **Deltas de texto:** `choices[0].delta.content` (string incremental).
- **Deltas de tool calls:** `choices[0].delta.tool_calls[]` com `index` (inteiro). O primeiro chunk de cada `index` traz `id`, `type: "function"`, `function.name`; chunks seguintes trazem apenas `index` e `function.arguments` (fragmentos de string JSON a concatenar).
- **Usage em streaming:** **Ausente por padrão.** Só é emitido num chunk final extra (com `choices: []`) quando o request inclui `"stream_options": {"include_usage": true}`.
- **Finish reason:** Emitido no último chunk com `choices[0].finish_reason != null` (antes do chunk de usage e antes de `[DONE]`).

---

## 2. Responses API Streaming (`POST /v1/responses`, `stream: true`)

- **Formato SSE:** Eventos **tipados e nomeados** (`event: <type>\ndata: {"type": "<type>", "sequence_number": N, ...}\n\n`).
- **Sentinela `[DONE]`:** Não é necessária nem usada como sinal semântico principal; o encerramento é sinalizado por `response.completed`, `response.incomplete` ou `response.failed`.
- **Ordenação garantida:** Cada evento carrega `sequence_number` monotonicamente crescente.

### Sequência canônica de eventos (texto + tool call)

1. `response.created` — envelope inicial da resposta (`status: "in_progress"`, `output: []`).
2. `response.in_progress` — início do processamento.
3. Para cada item de saída (`output_index`):
   - `response.output_item.added` — anuncia novo item (`reasoning`, `message`, `function_call`, `mcp_call`, etc.).
   - Se `reasoning`: `response.reasoning_summary_part.added` → `response.reasoning_summary_text.delta`* → `response.reasoning_summary_text.done` → `response.reasoning_summary_part.done`.
   - Se `message`: `response.content_part.added` → `response.output_text.delta`* (ou `response.refusal.delta`*) → `response.output_text.done` → `response.content_part.done`.
   - Se `function_call`: `response.function_call_arguments.delta`* → `response.function_call_arguments.done`.
   - `response.output_item.done` — item finalizado (fonte da verdade para reconciliação).
4. `response.completed` (ou `response.incomplete` / `response.failed`) — resposta consolidada contendo `response.usage` completo.
5. `error` — erro de stream caso ocorra falha após HTTP 200.

---

## 3. Armadilhas comuns para implementação de adapters

1. **Tool arguments fragmentados:** Em ambos os protocolos, `arguments` chega em pedaços de JSON inválido intermediário; só faça `json.loads()` após `finish_reason: "tool_calls"` (Chat) ou `response.function_call_arguments.done` (Responses).
2. **`usage` nulo no Chat Completions:** Clientes que esquecem `stream_options.include_usage: true` nunca recebem contagem de tokens no stream.
3. **Chunks vazios:** Chat Completions pode enviar chunks com `delta: {}` ou `choices: []`; o parser deve tolerá-los sem erro.
