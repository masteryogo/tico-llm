# Comparação de Protocolos de Streaming (SSE)

| Característica | OpenAI Chat | OpenAI Responses | Anthropic Messages | Google Gemini (`?alt=sse`) | Qwen DashScope Native |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Ativação** | Body `"stream": true` | Body `"stream": true` | Body `"stream": true` | Path `:streamGenerateContent?alt=sse` | Header `X-DashScope-SSE: enable` + `incremental_output: true` |
| **Campo `event:` nomeado** | Não (apenas `data:`) | Sim (`response.*`) | Sim (`message_*`, `content_block_*`, `ping`, `error`) | Não (apenas `data:`) | Sim (`event:result`, `event:error`) |
| **Sentinela de fim** | `data: [DONE]` | `response.completed` / `.incomplete` / `.failed` | `message_stop` | EOF HTTP (último chunk traz `finishReason`) | EOF HTTP (`finish_reason != "null"`) |
| **Número de sequência** | Não | Sim (`sequence_number`) | Índice por bloco (`index`) | Não | `id:N` SSE |
| **Keep-alive explícito** | Não | Não | Sim (`event: ping`) | Não | Comentário `:HTTP_STATUS/200` |
| **Deltas de texto** | `choices[0].delta.content` | `response.output_text.delta` (`delta`) | `content_block_delta` (`delta.type: "text_delta"`) | `candidates[0].content.parts[].text` | `output.choices[0].message.content` (acumulado se `incremental_output=false`!) |
| **Deltas de reasoning** | Não exposto | `response.reasoning_summary_text.delta` | `thinking_delta` + **`signature_delta`** | `part.thought: true` + `part.thoughtSignature` | `message.reasoning_content` (ou `delta.reasoning_content` no modo compatível) |
| **Deltas de tool calls** | `delta.tool_calls[].function.arguments` (fragmentos JSON string) | `response.function_call_arguments.delta` (fragmentos JSON string) | `content_block_start(tool_use)` + `input_json_delta` (fragmentos JSON string) | `part.functionCall` geralmente completo (dict já parseado) | `tool_calls[].function.arguments` (fragmentos JSON string) |
| **Onde chega `usage`** | Apenas no chunk final extra (`choices: []`) se `stream_options.include_usage: true` | Em `response.completed` (`response.usage`) | **Dividido:** `input_tokens` + cache em `message_start`; `output_tokens` final em `message_delta` | Cumulativo nos chunks (`usageMetadata`), definitivo no último | Em todos os chunks (`usage`), definitivo no último |
| **Erros mid-stream** | Chunk/fechamento ou erro JSON | `event: error` / `response.failed` | `event: error` | Objeto `google.rpc.Status` no stream | `event:error` com `{code, message, request_id}` |

---

## Implicações para Adapters de Streaming em `tico-llm`

1. **Máquina de estados por protocolo:** Um adapter de servidor que expõe múltiplos protocolos sobre o mesmo gerador local (`llama.cpp`) deve manter estado de emissão distinto:
   - Para **Anthropic**: abrir/fechar explicitamente cada `content_block` (`thinking` → `content_block_stop` → `text` → `content_block_stop` → `tool_use` → `content_block_stop`) e dividir `usage` entre `message_start` e `message_delta`.
   - Para **OpenAI Responses**: manter contador `sequence_number`, `output_index`, `content_index` e emitir `*.done` reconciliando o texto completo.
   - Para **OpenAI Chat**: emitir chunk de `usage` separado com `choices: []` somente se `stream_options.include_usage` for `true`, e sempre finalizar com `data: [DONE]`.
   - Para **Gemini**: emitir objetos `GenerateContentResponse` completos sem `[DONE]`, só populando `finishReason` no último chunk.
