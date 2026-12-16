# Qwen — Modos de Compatibilidade OpenAI e Anthropic no Model Studio

**Fontes oficiais:** Alibaba Cloud Model Studio Documentation (consultado em 2026-12-15).

> **Aviso de rigor:** Compatibilidade de protocolo no Model Studio **não é implementação integral 1:1** das APIs OpenAI ou Anthropic. Abaixo estão catalogados os desvios e extensões reais.

---

## 1. OpenAI-Compatible Mode (`/compatible-mode/v1`)

### Endpoints expostos
- `POST /compatible-mode/v1/chat/completions`
- `POST /compatible-mode/v1/responses` (suporte à Responses API compatível com web search, code interpreter e histórico)
- `POST /compatible-mode/v1/embeddings`
- `POST /compatible-mode/v1/files`, `POST /compatible-mode/v1/batches`

### Desvios e Extensões Qwen vs. OpenAI Padrão

| Aspecto | OpenAI Padrão | Qwen Model Studio (`/compatible-mode/v1`) |
| :--- | :--- | :--- |
| **Ativar Thinking** | `reasoning_effort` (Chat) ou `reasoning: {effort, summary}` (Responses) | **`enable_thinking: true`** e **`thinking_budget: N`** (passados em `extra_body` no SDK OpenAI; no nível raiz em Batch JSONL). |
| **Campo de Reasoning na Resposta** | Não exposto em Chat Completions (apenas `reasoning_tokens`) | Exposto em **`choices[0].message.reasoning_content`** e **`choices[0].delta.reasoning_content`** (streaming). |
| **Streaming obrigatório em modelos thinking-only** | Opcional | Modelos puramente thinking (ex.: variantes QwQ / thinking-only) frequentemente exigem `stream: true` para entrega de `reasoning_content` sem timeout. |
| **Web Search integrada** | Hosted tool `web_search` na Responses API | Extensão proprietária `enable_search: true` e `search_options` em `extra_body`. |
| **Context Caching** | Automático (prefixo) | Implícito + suporte a caching explícito via marcação específica dependendo do endpoint/modelo. |
| **Erros** | `{"error": {"message", "type", "param", "code"}}` | Envelope OpenAI acrescido de `request_id` (ou erro nativo se roteado fora do proxy compatível). |

---

## 2. Anthropic-Compatible Mode (`/apps/anthropic/v1/messages`)

- **Endpoint:** `POST https://{WorkspaceId}.{region}.maas.aliyuncs.com/apps/anthropic/v1/messages`
- **Finalidade:** Permite conectar clientes Anthropic (incluindo ferramentas de agente que falam Messages API) diretamente a modelos Qwen.
- **Mapeamento de Thinking:** A camada traduz `thinking: {"type": "enabled", "budget_tokens": N}` para `enable_thinking` + `thinking_budget` no backend DashScope e devolve blocos `thinking` + `text`.
- **Limitações conhecidas:** Nem todos os headers `anthropic-beta` ou server tools exclusivos da Anthropic (`computer_use`, `web_fetch` específico, etc.) possuem paridade no Model Studio.
