# Anthropic — Thinking, Redacted Thinking e Prompt Caching

**Fontes oficiais:** `schemas/official/anthropic/thinking_config_param.py`, `content_block.py`, `usage.py` (`anthropic-sdk-python` `v2.9.0`).

---

## 1. Modos de Thinking (`thinking`)

O union `ThinkingConfigParam` define 4 variantes:

| Variante | Payload | Comportamento |
| :--- | :--- | :--- |
| **Extended Thinking (Manual)** | `{"type": "enabled", "budget_tokens": 10000}` | `budget_tokens >= 1024` e obrigatoriamente `< max_tokens`. Tokens de thinking contam dentro de `max_tokens`. |
| **Adaptive Thinking** | `{"type": "adaptive", "display": "summarized"}` | O modelo decide dinamicamente quando e quanto pensar; profundidade ajustável via `output_config.effort` (`low`, `medium`, `high`, `max`). |
| **Between Tools** | `{"type": "between_tools"}` | Raciocínio focado entre chamadas de ferramentas. |
| **Disabled** | `{"type": "disabled"}` | Desabilita thinking explicitamente. |

### Restrições críticas de Thinking
1. **Invariância multi-turn obrigatória:** Quando o modelo retorna blocos `{"type": "thinking", "thinking": "...", "signature": "..."}` ou `{"type": "redacted_thinking", "data": "..."}` num turno `assistant` (especialmente em loops com `tool_use`), o cliente **DEVE** reenviar esses blocos **exatamente como recebidos** (mesmo texto, `signature` e `data`) no histórico. Alterar ou remover gera `400 invalid_request_error`.
2. **Sampling:** Com extended thinking ativo, `temperature` não pode ser alterada livremente (deve ser omitida ou mantida em `1.0`, conforme regra do modelo) e `top_k` / `top_p` têm restrições.
3. **Contabilização:** `usage.output_tokens` **já inclui** os tokens de thinking (é o total faturado); `usage.output_tokens_details` fornece decomposição read-only para observabilidade.

---

## 2. Prompt Caching Explícito (`cache_control`)

Ao contrário da OpenAI (caching automático por prefixo), a Anthropic utiliza **breakpoints explícitos** com `cache_control: {"type": "ephemeral", "ttl": "5m" | "1h"}` aplicáveis em:
- Blocos de `system[]`
- Definições de `tools[]`
- Blocos de `messages[].content[]` (`text`, `image`, `document`, `tool_result`)

### Armadilha crítica na contabilidade de tokens (`usage`)
Conforme documentado em `schemas/official/anthropic/message.py` (linhas 137–138):
> *"Total input tokens in a request is the summation of `input_tokens`, `cache_creation_input_tokens`, and `cache_read_input_tokens`."*

Ou seja:
- `input_tokens` **NÃO inclui** `cache_creation_input_tokens` nem `cache_read_input_tokens`.
- Total real de entrada = `input_tokens + (cache_creation_input_tokens or 0) + (cache_read_input_tokens or 0)`.
- Isso é **oposto** à OpenAI (`prompt_tokens` já inclui `cached_tokens`) e ao Gemini (`promptTokenCount` já inclui `cachedContentTokenCount`).
