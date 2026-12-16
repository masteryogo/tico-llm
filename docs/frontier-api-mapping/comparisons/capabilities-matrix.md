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
| **Function / Tool Calling** | Nativo | Nativo | Nativo | Nativo | **Sim (cond. ao modelo)** — depende do chat template (Qwen3, Llama 3.x, Mistral) + parser de tool calls no runtime local. |
| **Structured Outputs (JSON Schema strict)** | Runtime + Modelo | Runtime + Modelo | Runtime + Modelo | Runtime + Modelo | **Sim (via GBNF / grammar)** — `llama.cpp` suporta constrained decoding por JSON Schema no runtime. |
| **Thinking / Reasoning visível** | Cond. Versão (apenas `summary` na Responses API) | Cond. Versão (`thinking` + `signature`) | Cond. Versão (`thought: true` + `thoughtSignature`) | Cond. Versão (`reasoning_content`) | **Parcial** — modelos open-weight (Qwen3, DeepSeek-R1) emitem `<think>...</think>` que o runtime local separa em `reasoning_content`; **não existe** `signature`/`encrypted_content` criptográfico. |
| **Thinking Budget / Effort exato** | Cond. Versão (`effort`) | Cond. Versão (`budget_tokens` / `effort`) | Cond. Versão (`thinkingBudget` / `thinkingLevel`) | Cond. Versão (`thinking_budget`) | **Parcial** — `enable_thinking` on/off é reproduzível via chat template (ex.: Qwen3 `/think`, `/no_think`); teto rígido de tokens exige intervenção no sampler/stop-token do runtime. |
| **Image Understanding (Vision)** | Cond. Versão | Cond. Versão | Nativo | Cond. Versão (`qwen-vl`) | **Sim (cond. ao modelo)** — requer modelo VLM + projetor `mmproj` carregado. |
| **PDF Document Understanding nativo** | Runtime + Modelo | Nativo + Runtime (citações) | Nativo (`inlineData`/`fileData`) | Runtime / extração | **Não fiel sem pipeline** — modelos locais exigem extração de texto (ex.: `pypdf`) ou renderização de páginas em imagens para VLM. |
| **Audio / Video Understanding nativo** | Cond. Versão (áudio; sem vídeo nativo em chat) | Não suportado | **Nativo (áudio + vídeo + `videoMetadata`)** | Cond. Versão (`qwen-audio`, `qwen-omni`) | **Parcial / Limitado** — áudio exige Whisper/ASR separado ou modelo Omni local pesado; vídeo exige amostragem de frames pelo runtime. |
| **Prompt / Context Caching** | Runtime (automático) | Runtime (explícito `cache_control`) | Runtime (`cachedContents` + implícito) | Runtime (implícito) | **Parcial (KV-cache local)** — `llama.cpp` suporta reaproveitamento de KV-cache por prefixo em RAM/disco, mas sem semântica de billing/TTL distribuído. |
| **Hosted Tools (Web Search, Code Execution)** | Runtime | Runtime (`server_tool_use`) | Runtime (`googleSearch`, `codeExecution`) | Runtime (`enable_search`) | **Não nativo** — exige ferramentas externas locais/MCP orquestradas pelo host. |
| **Remote MCP gerenciado pela API** | Runtime (Responses API) | Runtime (beta) | Externo (via SDK/cliente) | Externo / compatível parcial | **Via host local** — o próprio `tico-llm` atua como cliente MCP (não há "servidor cloud" executando chamadas remotas). |
| **Token Counting oficial** | Runtime (`/responses/input_tokens`) | Runtime (`/messages/count_tokens`) | Runtime (`:countTokens`) | Runtime (`/api/v1/tokenizer`) | **Sim (fiel)** — tokenizador exato do GGUF carregado localmente. |
