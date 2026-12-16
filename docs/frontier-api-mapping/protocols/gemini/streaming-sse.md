# Google Gemini — Streaming SSE (`:streamGenerateContent`)

**Fontes oficiais:** `schemas/official/gemini/generative_service.proto` (`rpc StreamGenerateContent`) e documentação oficial Gemini API.

---

## 1. Dois Modos de Transporte em `:streamGenerateContent`

1. **SSE (`?alt=sse` — recomendado):** `POST /v1beta/models/{model}:streamGenerateContent?alt=sse`
   - Retorna `Content-Type: text/event-stream`.
   - Cada evento é uma linha `data: <GenerateContentResponse JSON>\n\n` (sem campo `event:` nomeado e **sem** sentinela `[DONE]`; o encerramento é o fechamento limpo do stream HTTP após o chunk com `finishReason`).
2. **JSON Array Stream (sem `?alt=sse`):**
   - Retorna um array JSON `[ {...}, {...} ]` enviado incrementalmente — mais frágil para parsers HTTP genéricos; adapters devem **sempre** usar `?alt=sse`.

---

## 2. Semântica dos Chunks SSE

- Cada evento `data:` é um objeto completo `GenerateContentResponse` válido (mesmo schema da resposta síncrona!).
- **Deltas de texto / pensamento:** Cada chunk traz apenas os novos fragmentos em `candidates[0].content.parts[]`:
  - Parte com `"thought": true` → delta de raciocínio.
  - Parte sem `thought` (ou `thought: false`) com `text` → delta de resposta visível.
- **Function Calls em streaming:** Diferente de OpenAI (`arguments` fragmentados em string) e Anthropic (`input_json_delta`), no Gemini o objeto `functionCall: {name, args}` normalmente chega **completo em uma única parte** (já como objeto JSON estruturado), podendo vir acompanhado de `thoughtSignature` na mesma `Part`.
- **Usage & Finish Reason:** `usageMetadata` pode aparecer em vários chunks com valores cumulativos crescentes; o valor definitivo e o `candidates[0].finishReason` (`"STOP"`, `"MAX_TOKENS"`, `"SAFETY"`, etc.) chegam no último chunk.

---

## 3. Armadilhas para Adapters

1. **Não descartar `thoughtSignature` durante streaming:** Se um chunk intermediário ou final contiver `part.thoughtSignature`, o adapter deve armazená-lo associado ao turno `model` para reenvio multi-turn.
2. **Múltiplas `parts` por chunk:** Um único chunk pode conter simultaneamente uma parte `thought: true` e uma parte `text` ou `functionCall` — sempre iterar sobre `candidates[0].content.parts`.
3. **Sem `[DONE]`:** Não espere `data: [DONE]`; finalize no EOF do stream HTTP e valide presença de `finishReason`.
