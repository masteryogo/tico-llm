# Matriz de Capacidades: Nativo vs. Runtime vs. Externo vs. Reproduzível Localmente

Legenda de classificação (Seção 5):
- **Nativo**: capacidade intrínseca do modelo.
- **Cond. Versão**: depende da família/geração específica do modelo.
- **Runtime**: fornecido pela infraestrutura/API do provedor (não pelos pesos isolados).
- **Externo**: depende de cliente/ferramenta externa.
- **Não suportado**: ausente na API pública oficial.

| Capacidade | OpenAI | Anthropic | Google Gemini | Qwen (DashScope) | Reproduzível em Modelos Locais (`tico-llm` / `llama.cpp`)? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Chat / Streaming básico** | Nativo | Nativo | Nativo | Nativo | **Sim (fiel)** — nativo em `llama.cpp` / GGUF. |
| **Function / Tool Calling** | Nativo | Nativo | Nativo | Nativo | **Implementado (`ToolLoop v2`)** — `tools/loop.py` com recuperação de JSON em texto, self-correction por `required`, anti-loop e `search_text` ranqueado (`tools/native.py`). |
| **Structured Outputs (JSON Schema strict)** | Runtime + Modelo | Runtime + Modelo | Runtime + Modelo | Runtime + Modelo | **Sim (via GBNF / grammar)** — `llama-server` suporta constrained decoding por JSON Schema via `response_format` repassado pelo daemon. |
| **Thinking / Reasoning visível** | Cond. Versão (apenas `summary` na Responses API) | Cond. Versão (`thinking` + `signature`) | Cond. Versão (`thought: true` + `thoughtSignature`) | Cond. Versão (`reasoning_content`) | **Implementado (`core/reasoning.py`)** — `ThinkingStreamParser` separa `<think>` e `reasoning_content` (exibidos *dimmed*/colapsados na CLI, TUI e Desktop) e limpa `<think>` entre turnos; **não existe** `signature`/`encrypted_content` criptográfico. |
| **Thinking Budget / Effort exato** | Cond. Versão (`effort`) | Cond. Versão (`budget_tokens` / `effort`) | Cond. Versão (`thinkingBudget` / `thinkingLevel`) | Cond. Versão (`thinking_budget`) | **Implementado (parcial, `core/reasoning.py`)** — `reasoning_effort` (`none`/`low`/`medium`/`high`) + `chat_template_kwargs.enable_thinking` para Qwen3 (`qwen3-4b-q4`, `qwen3-8b-q4`) + *hard budget guard* em streaming (teto de 35% de `ctx_size`). |
| **Image Understanding (Vision)** | Cond. Versão | Cond. Versão | Nativo | Cond. Versão (`qwen-vl`) | **Sim (cond. ao modelo)** — requer modelo VLM + projetor `mmproj` carregado. |
| **PDF Document Understanding nativo** | Runtime + Modelo | Nativo + Runtime (citações) | Nativo (`inlineData`/`fileData`) | Runtime / extração | **Via pipeline RAG local (`pypdf`)** — extração de texto para FTS5/BM25 em `core/rag.py`. |
| **Audio / Video Understanding nativo** | Cond. Versão (áudio; sem vídeo nativo em chat) | Não suportado | **Nativo (áudio + vídeo + `videoMetadata`)** | Cond. Versão (`qwen-audio`, `qwen-omni`) | **Parcial / Limitado** — áudio exige Whisper/ASR separado ou modelo Omni local pesado; vídeo exige amostragem de frames pelo runtime. |
| **Prompt / Context Caching & Compactação** | Runtime (automático) | Runtime (explícito `cache_control`) | Runtime (`cachedContents` + implícito) | Runtime (implícito) | **Implementado (`core/context.py`)** — `ContextBudgetManager` preserva o prefixo `system` imutável para manter o KV-cache do `llama-server` aquecido e compacta `tool_result`/turnos antigos em 2 estágios acima de 75% do `ctx_size`. |
| **Hosted Tools (Web Search, Code Execution)** | Runtime | Runtime (`server_tool_use`) | Runtime (`googleSearch`, `codeExecution`) | Runtime (`enable_search`) | **Não nativo** — substituído por ferramentas locais (`rag_search`, `search_docs`, `search_text`, `find_file`, `read_file`, Git) e servidores MCP locais. |
| **Remote MCP gerenciado pela API** | Runtime (Responses API) | Runtime (beta) | Externo (via SDK/cliente) | Externo / compatível parcial | **Implementado via host local (`tools/mcp_client.py`)** — o próprio `tico-llm` atua como cliente MCP sobre stdio com política de aprovação interativa. |
| **Token Counting oficial** | Runtime (`/responses/input_tokens`) | Runtime (`/messages/count_tokens`) | Runtime (`:countTokens`) | Runtime (`/api/v1/tokenizer`) | **Implementado (`core/local_runtime.py`)** — `LocalLlamaRuntime.tokenize()` consulta `POST /tokenize` do `llama-server` (com fallback determinístico em `core/context.py`). |
