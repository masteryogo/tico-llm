# Anthropic — Streaming SSE (`/v1/messages`, `stream: true`)

**Fontes oficiais:** `schemas/official/anthropic/raw_message_stream_event.py` (`anthropic-sdk-python` `v2.9.0`) e documentação oficial de Streaming.

---

## 1. Formato SSE

Cada frame SSE possui **ambos** `event:` e `data:` com `type` espelhando o nome do evento:

```text
event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Ola"}}
```

Não existe sentinela `[DONE]`. O encerramento formal é o evento `message_stop`.

---

## 2. Ciclo de Vida e Ordem dos Eventos

1. **`message_start`**: Envia esqueleto de `message` com `content: []`, `stop_reason: null`, `usage: {input_tokens, output_tokens, cache_creation_input_tokens?, cache_read_input_tokens?}`.
2. **Para cada bloco `index = 0, 1, ...`** (ex.: `thinking` no índice 0, `text` no índice 1, `tool_use` no índice 2):
   - **`content_block_start`**: Declara `index` e `content_block` inicial (`{type: "thinking", thinking: "", signature: ""}`, `{type: "text", text: ""}` ou `{type: "tool_use", id, name, input: {}}`).
   - **`content_block_delta`** (0..N vezes): Discriminado por `delta.type`:
     - `text_delta`: `{"type": "text_delta", "text": "..."}`
     - `thinking_delta`: `{"type": "thinking_delta", "thinking": "..."}`
     - `signature_delta`: `{"type": "signature_delta", "signature": "..."}` (enviado antes do `content_block_stop` do bloco `thinking`!)
     - `input_json_delta`: `{"type": "input_json_delta", "partial_json": "..."}` (fragmentos de JSON dos argumentos do `tool_use`)
     - `citations_delta`: citações incrementais quando habilitado
   - **`content_block_stop`**: Fecha o bloco de índice `index`.
3. **`message_delta`**: Envia `delta: {stop_reason, stop_sequence}` e `usage` cumulativo de saída (`output_tokens`).
4. **`message_stop`**: Encerra o stream.

### Eventos intercalados permitidos em qualquer ponto
- **`ping`**: Keep-alive (`{"type": "ping"}`) — deve ser ignorado pelo parser.
- **`error`**: Falha mid-stream após HTTP 200 (`{"type": "error", "error": {"type": "...", "message": "..."}}`).

---

## 3. Regras para Reconstrução Fiel em Adapters

1. **Capturar `signature_delta`:** Se um adapter ignorar `signature_delta` durante o streaming, o bloco `thinking` reconstruído ficará sem `signature` válida e causará `400` no turno seguinte!
2. **Acumular `input_json_delta`:** Concatenar `partial_json` por `index` e executar `json.loads()` somente em `content_block_stop` (tratar string vazia como `{}`).
3. **Consolidar `usage`:** `input_tokens` e contadores de cache vêm no `message_start`; o `output_tokens` final vem no `message_delta`.
