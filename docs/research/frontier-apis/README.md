# Pesquisa Técnica: APIs Frontier (Referência Externa)

> **Nota:** Este diretório guarda material de **pesquisa técnica externa** sobre as APIs públicas da OpenAI, Anthropic, Google Gemini e Qwen (DashScope). Ele **não** descreve endpoints do Tico — a documentação do produto vive em [`docs/architecture.md`](../../architecture.md), [`docs/reference.md`](../../reference.md) e [`docs/user-guide.md`](../../user-guide.md).

---

## O que o Tico adotou desta pesquisa

Esta análise serviu de base para o **Reasoning & Agentic Harness** do Tico (calibrado para modelos locais de 1B–8B em 4–16 GB RAM):

| Conceito Frontier | Adoção no Tico |
| :--- | :--- |
| `reasoning.effort` / `thinking.budget_tokens` / `enable_thinking` | `tico_llm/core/reasoning.py` (`ThinkingStreamParser`, teto de 35% do `ctx_size`, remoção de `<think>` entre turnos) + modelos `qwen3-4b-q4` e `qwen3-8b-q4` em `tico_llm/core/catalog.py`. |
| `/v1/responses/compact` / `:countTokens` / estabilidade de prefixo KV-cache | `tico_llm/core/context.py` (`ContextBudgetManager` em 2 estágios preservando `system`, truncamento head+tail 65%/35%) + `LocalLlamaRuntime.tokenize()`. |
| `is_error` estruturado / guardrails de loop agêntico | `tico_llm/tools/loop.py` (`ToolLoop v2`: self-correction por `required`, detector anti-loop, `max_calls_per_turn`) e `tico_llm/tools/native.py` (`search_text` ranqueado). |
| Separação de raciocínio vs. resposta visível | Bloco *dimmed*/colapsável de `reasoning_content` na CLI (`chat_ui.py`), TUI (`tui_app.py`) e Desktop (`desktop/src/`). |

---

## Estrutura (13 documentos de referência)

- **`comparisons/`** — síntese comparativa entre os 4 laboratórios:
  - [endpoint-matrix.md](comparisons/endpoint-matrix.md)
  - [schema-comparison.md](comparisons/schema-comparison.md)
  - [capabilities-matrix.md](comparisons/capabilities-matrix.md)
  - [streaming-comparison.md](comparisons/streaming-comparison.md)
  - [multimodal-comparison.md](comparisons/multimodal-comparison.md)
  - [semantic-differences.md](comparisons/semantic-differences.md)
- **`laboratories/`** — resumo técnico por laboratório ([openai.md](laboratories/openai.md), [anthropic.md](laboratories/anthropic.md), [gemini.md](laboratories/gemini.md), [qwen.md](laboratories/qwen.md)).
- **`references/`** — URLs oficiais, commits/tags verificados (`2026-12-15`) e depreciações ([sources.md](references/sources.md), [versions.md](references/versions.md)).
