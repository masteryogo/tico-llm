# Diferenças Semânticas e Análise de Normalização (Seção 9)

Este documento analisa como os contratos de **OpenAI**, **Anthropic**, **Google Gemini** e **Qwen (DashScope)** podem ser mapeados para uma interface interna comum em uma plataforma local (ex.: `tico-llm`), **sem forçar equivalências artificiais** e documentando explicitamente toda **perda de informação** e **restrição de compatibilidade**.

---

## 1. Messages e Content Blocks

1. **Representação original:**
   - **OpenAI Chat:** `messages[]` com `content` polimórfico (`string | ContentPart[] | null`).
   - **OpenAI Responses:** Lista heterogênea `input[]` / `output[]` de **itens** (`message`, `reasoning`, `function_call`, `function_call_output`, `mcp_call`).
   - **Anthropic:** `messages[]` com `content` (`string | ContentBlock[]`) onde `thinking`, `redacted_thinking`, `text`, `tool_use` e `tool_result` convivem no mesmo array.
   - **Gemini:** `contents[]` onde todo turno exige `parts[]` (`Part` com `oneof data`: `text`, `inlineData`, `fileData`, `functionCall`, `functionResponse`, `executableCode`).
   - **Qwen Native:** `input.messages[]` com `content` + campo irmão `reasoning_content` no `message`.
2. **Campos equivalentes:** Texto visível (`text`), mídia binária/URI (`image`, `audio`), chamadas de função e resultados.
3. **Campos sem equivalência:** `partMetadata` e `videoMetadata` (Gemini), `cache_control` por bloco (Anthropic), `refusal` estruturado (OpenAI), `container` / `diagnostics` (Anthropic), `executableCode` (Gemini).
4. **Conversão recomendada:** Representar internamente cada turno como uma sequência ordenada de **blocos tipados** (`TextBlock`, `ThinkingBlock`, `ToolCallBlock`, `ToolResultBlock`, `MediaBlock`) com dicionário opcional `provider_extensions` para preservar metadados opacos sem descartá-los.
5. **Perdas inevitáveis:** Ao degradar um array heterogêneo de blocos para `content: string` (ex.: modelos locais texto-only), perde-se ordenação entre texto, raciocínio e múltiplas tool calls.

---

## 2. Roles e Participantes

1. **Representação original:**
   - **OpenAI:** `developer`, `system`, `user`, `assistant`, `tool`.
   - **Anthropic:** `user`, `assistant` (`system` é top-level; `tool_result` vai dentro de `user`).
   - **Gemini:** `user`, `model`, `function` (`systemInstruction` é top-level).
   - **Qwen:** `system`, `user`, `assistant`, `tool`.
2. **Equivalência parcial e restrições:**
   - `developer` (OpenAI) vs. `system`: OpenAI define precedência hierárquica explícita (`developer > user`). Ao converter para Anthropic/Gemini/Qwen, `developer` e `system` são concatenados no prompt de sistema, **perdendo a distinção entre instrução de sistema e instrução de desenvolvedor**.
   - **Anthropic exige alternância estrita e primeira mensagem `user`:** Se o histórico interno contiver mensagens consecutivas do mesmo role (ex.: dois `tool` seguidos convertidos para `user`), o adapter Anthropic **deve mesclar** os blocos `tool_result` em uma única mensagem `role: "user"`.
   - **Prefill de `assistant`:** Suportado em Anthropic (conforme modelo), não suportado de forma uniforme em OpenAI Responses.

---

## 3. Tool Calls e Tool Results

1. **Representação original:**
   - **OpenAI:** `tool_calls[].function.arguments` é **string JSON**; retorno usa `role: "tool"` + `tool_call_id` (Chat) ou item `function_call_output` + `call_id` (Responses).
   - **Anthropic:** `tool_use.input` é **dict JSON**; retorno usa bloco `tool_result` com `tool_use_id` + `is_error?` dentro de `role: "user"`.
   - **Gemini:** `functionCall.args` é **dict JSON** (`id` opcional!); retorno usa `Part.functionResponse` com `name` + `response` **obrigatoriamente dict**.
   - **Qwen:** `tool_calls[].function.arguments` (string JSON) no modo compatível e nativo.
2. **Incompatibilidades críticas:**
   - **Tipo de `arguments`/`input`/`args`:** Um modelo local ou OpenAI pode emitir JSON malformado durante streaming ou falha; ao converter para Anthropic/Gemini (que exigem `dict`), o adapter precisa tratar `JSONDecodeError` explicitamente.
   - **Tipo do retorno da ferramenta:** OpenAI e Anthropic aceitam string livre no resultado; **Gemini exige objeto JSON (`Struct`)** em `functionResponse.response` — strings puras devem ser encapsuladas (ex.: `{"result": "..."}`).
   - **Flag `is_error`:** Nativo em Anthropic (`tool_result.is_error: true`); sem campo estruturado equivalente em OpenAI Chat ou Gemini (precisa ser codificado no payload textual/JSON).
   - **Correlação por ID vs. Nome:** OpenAI e Anthropic correlacionam por `id`/`tool_use_id`; Gemini historicamente correlaciona por `name` (com `id` opcional em versões recentes).

---

## 4. Thinking e Reasoning

1. **Representação original:**
   - **OpenAI Responses:** `reasoning: {effort, summary}` → output item `reasoning` (`summary[]`, `encrypted_content`). Chat Completions não retorna texto de reasoning.
   - **Anthropic:** `thinking: {type: "enabled"|"adaptive"|"between_tools"|"disabled", budget_tokens?}` → blocos `thinking` (`thinking`, **`signature`**) e `redacted_thinking` (`data`).
   - **Gemini:** `thinkingConfig: {includeThoughts, thinkingBudget? | thinkingLevel?}` → `Part` com `thought: true` + **`thoughtSignature`** (bytes base64).
   - **Qwen:** `enable_thinking: bool` + `thinking_budget: int` → `reasoning_content: string`.
2. **Perdas e restrições de compatibilidade (CRÍTICO):**
   - **Estado criptográfico não portátil:** `signature` (Anthropic), `encrypted_content` (OpenAI) e `thoughtSignature` (Gemini) são **opacos e vinculados ao provedor/modelo de origem**. Não podem ser traduzidos entre laboratórios nem sintetizados por um modelo local!
   - **Invariância multi-turn:** Se um cliente fizer round-trip multi-turn com tool calling em Anthropic ou Gemini 3/4, a interface interna **DEVE preservar o bloco opaco original** para o mesmo provedor; ao trocar de provedor no meio da conversa, deve descartar assinaturas incompatíveis e degradar apenas para texto/resumo quando seguro.
   - **Budget vs. Effort:** Mapear `effort: "low"|"medium"|"high"` para `budget_tokens` inteiro (ou vice-versa) é uma **aproximação heurística**, não uma equivalência exata.

---

## 5. Structured Outputs

1. **Representação original:**
   - **OpenAI:** `json_schema` com `strict: true` exige `additionalProperties: false` e todos os campos em `required` (opcionais viram `["string", "null"]`).
   - **Gemini:** `responseSchema` usa tipos em `UPPERCASE` (`OBJECT`, `STRING`) e subset OpenAPI 3.0; `responseJsonSchema` aceita JSON Schema padrão.
   - **Anthropic:** `output_config.format` ou `tool_choice: {type: "tool"}`.
   - **Local (`llama.cpp`):** Compilação de JSON Schema para gramática GBNF.
2. **Limitações de conversão:** Recursos avançados de JSON Schema (`patternProperties`, `dependentRequired`, `oneOf` complexo) têm suporte desigual entre provedores e compiladores GBNF locais.

---

## 6. Usage e Token Accounting

| Campo | OpenAI | Anthropic | Gemini | Qwen |
| :--- | :--- | :--- | :--- | :--- |
| **Input total** | `prompt_tokens` / `input_tokens` (**JÁ inclui `cached_tokens`**) | **`input_tokens + cache_creation_input_tokens + cache_read_input_tokens`** (`input_tokens` **NÃO** inclui cache!) | `promptTokenCount` (**JÁ inclui `cachedContentTokenCount`**) | `input_tokens` / `prompt_tokens` |
| **Output total** | `completion_tokens` / `output_tokens` (**JÁ inclui `reasoning_tokens`**) | `output_tokens` (**JÁ inclui thinking**; `output_tokens_details` é read-only) | `candidatesTokenCount` (**separado** de `thoughtsTokenCount`; soma em `totalTokenCount`) | `output_tokens` (`output_tokens_details.reasoning_tokens`) |

> **Regra de ouro para normalização:** Nunca copie `input_tokens` da Anthropic diretamente para um campo `total_input_tokens` sem somar `cache_creation_input_tokens` e `cache_read_input_tokens`. Da mesma forma, no Gemini, `output_tokens_total` de faturamento deve considerar `candidatesTokenCount + thoughtsTokenCount`.

---

## 7. Streaming Events, Multimodalidade e Erros

- **Streaming:** Não tente repassar chunks SSE brutos entre protocolos. Normalize para um stream interno de eventos semânticos (`StreamStart`, `ReasoningDelta`, `TextDelta`, `ToolCallStart`, `ToolCallArgsDelta`, `ToolCallEnd`, `UsageUpdate`, `StreamEnd`, `StreamError`) e serialize na saída conforme o protocolo alvo.
- **Erros e Retry:**
  - Retryable (backoff exponencial): OpenAI `429`/`500`/`503`, Anthropic `429`/`500`/`529` (`overloaded_error`), Gemini `429` (`RESOURCE_EXHAUSTED`)/`500`/`503`/`504`, Qwen `429`/`500`/`503`.
  - Não retryable (erro de contrato): `400` (`invalid_request_error` / `INVALID_ARGUMENT` / `InvalidParameter`), `401`, `403`, `404`, `413` (`request_too_large`).

---

## 8. Síntese para Plataforma de Execução Local (`tico-llm`)

1. **Já implementado no harness do `tico-llm`:**
   - **Reasoning & Thinking (`tico_llm/core/reasoning.py`):** `reasoning_effort` (`none`/`low`/`medium`/`high`), `thinking_budget` (teto de 35% do `ctx_size`), `chat_template_kwargs.enable_thinking` para modelos híbridos (`qwen3-4b-q4`, `qwen3-8b-q4`), `ThinkingStreamParser` (separa `<think>` e `reasoning_content`, exibidos *dimmed*/colapsados na CLI, TUI e Desktop) e remoção de `<think>` do histórico entre turnos.
   - **Gestão de Contexto & KV-Cache (`tico_llm/core/context.py` + `core/local_runtime.py`):** `LocalLlamaRuntime.tokenize()` via `/tokenize`, truncamento head+tail dinâmico (65%/35%) e `ContextBudgetManager` em 2 estágios (folding de `tool_result` antigos → descarte de pares atômicos antigos) preservando o prefixo `system` imutável.
   - **ToolLoop v2 (`tico_llm/tools/loop.py` + `tools/native.py`):** validação de campos `required` com erro estruturado de self-correction, detector anti-loop para chamadas duplicadas, `max_calls_per_turn`, e `search_text` ranqueado (definições de código-fonte antes de `tests/` e `docs/`).
2. **Reproduzível em etapas futuras (adapters de protocolo):**
   - Endpoints inbound dedicados para Anthropic Messages (`/v1/messages`, `/v1/messages/count_tokens`), OpenAI Responses (`/v1/responses`, `/v1/responses/input_tokens`) e Gemini Native (`:generateContent`, `:streamGenerateContent?alt=sse`, `:countTokens`), usando os schemas e fixtures deste catálogo como testes de conformidade.
3. **O que NÃO pode ser reproduzido fielmente sem suporte externo/cloud:** `signature` / `redacted_thinking` criptográfico (Anthropic), `thoughtSignature` (Gemini 3/4), `encrypted_content` (OpenAI ZDR), Hosted Tools (`web_search`, `googleSearch`, `code_execution` sandboxed, `enable_search`) e compreensão nativa de vídeo+áudio sem pipeline multimodal dedicado.
