# OpenAI — Responses API (`/v1/responses`)

**Fonte oficial:** `schemas/official/openai/openapi.yaml` (OpenAPI 3.1.0, spec `2.3.0`, commit `840890ea`) e `openai/openai-python` (`v3.9.0`).

---

## 1. Visão Geral e Endpoints

A **Responses API** é a interface primária da OpenAI para fluxos agênticos, reasoning avançado, estado opcional no servidor, ferramentas hospedadas e MCP remoto.

| Endpoint | Método | Finalidade |
| :--- | :--- | :--- |
| `/v1/responses` | `POST` | Criar resposta síncrona, em streaming SSE ou em modo `background: true`. |
| `/v1/responses/{response_id}` | `GET` / `DELETE` | Recuperar ou deletar resposta armazenada (`store: true`). |
| `/v1/responses/{response_id}/cancel` | `POST` | Cancelar execução em background. |
| `/v1/responses/{response_id}/input_items` | `GET` | Listar itens de entrada persistidos (paginado via `after`, `before`, `limit`, `order`). |
| `/v1/responses/input_tokens` | `POST` | Contagem oficial de tokens de entrada para uma requisição Responses antes da geração. |
| `/v1/responses/compact` | `POST` | Compactação de histórico/contexto gerenciada pela API. |

---

## 2. Modelo de Dados: Itens em vez de apenas Mensagens

Ao contrário de Chat Completions (onde tudo é `messages[]`), a Responses API opera sobre uma lista heterogênea de **itens** (`input` e `output[]`):

### Principais tipos em `output[]` (discriminador `type`)
- `message`: resposta visível do assistente (`role: "assistant"`, `content[]` com `output_text` ou `refusal`).
- `reasoning`: item de raciocínio com `id`, `summary[]` (`{type: "summary_text", text}`) e opcionalmente `encrypted_content` (quando solicitado via `include: ["reasoning.encrypted_content"]` em modo stateless `store: false`).
- `function_call`: chamada de função definida pelo cliente (`id`, `call_id`, `name`, `arguments` como string JSON). O retorno do cliente entra no próximo `input[]` como item `{type: "function_call_output", call_id, output}`.
- `mcp_list_tools` / `mcp_call` / `mcp_approval_request`: ciclo de vida nativo de servidores **MCP remotos** (`Streamable HTTP` ou `HTTP/SSE`).
- Hosted tools: `web_search_call`, `file_search_call`, `code_interpreter_call`, `image_generation_call`, `computer_call`.

---

## 3. Reasoning e Preservação de Estado

```json
{
  "reasoning": {
    "effort": "high",
    "summary": "auto"
  },
  "include": ["reasoning.encrypted_content"]
}
```

- `effort`: `none | minimal | low | medium | high | xhigh | max`.
- `summary`: `auto | concise | detailed` — retorna resumos legíveis (não o CoT bruto interno).
- **Multi-turn stateless (`store: false`)**: para preservar a continuidade do raciocínio em tool loops sem armazenamento no servidor, o cliente solicita `include: ["reasoning.encrypted_content"]` e reenvia o item `reasoning` recebido no `input[]` do turno seguinte.
- **Multi-turn stateful (`store: true`)**: basta passar `previous_response_id` (ou `conversation`) e enviar apenas os novos itens.

---

## 4. Structured Outputs na Responses API

O campo mudou de `response_format` (Chat Completions) para **`text.format`**:
```json
{
  "text": {
    "format": {
      "type": "json_schema",
      "name": "order_extraction",
      "strict": true,
      "schema": { ... }
    }
  }
}
```
Note que `name`, `schema` e `strict` ficam **diretamente sob `text.format`**, e não aninhados dentro de um objeto `json_schema` como em Chat Completions.

---

## 5. Ferramentas e MCP Remoto

- Funções customizadas: `{ "type": "function", "name": "...", "description": "...", "parameters": {...}, "strict": true }` (estrutura plana — **sem** wrapper `function: {}` de Chat Completions).
- MCP remoto: `{ "type": "mcp", "server_label": "...", "server_url": "https://...", "require_approval": "never" | "always" | {...} }`.
- O runtime da OpenAI descobre as tools do servidor MCP (`mcp_list_tools`), invoca (`mcp_call`) ou pausa aguardando aprovação (`mcp_approval_request` → `mcp_approval_response`).
