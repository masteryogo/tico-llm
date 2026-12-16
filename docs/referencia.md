# Referência Técnica do Tico

Este documento é a referência factual da API HTTP, dos comandos da CLI, das
configurações e dos códigos de erro do Tico.

- Primeira vez com o Tico? Comece pelo [Guia do usuário](guia-do-usuario.md).
- Quer entender por que o sistema foi desenhado assim? Veja [Arquitetura](arquitetura.md).

*[Read in English](reference.md)*

## Sumário

- [API HTTP](#api-http)
  - [Autenticação e fronteira de confiança](#autenticação-e-fronteira-de-confiança)
  - [Endpoints](#endpoints)
  - [Chat completions (`/v1/chat/completions`)](#chat-completions-v1chatcompletions)
  - [Headers de roteamento e metadados da resposta](#headers-de-roteamento-e-metadados-da-resposta)
  - [Respostas de erro](#respostas-de-erro)
- [Referência da CLI](#referência-da-cli)
  - [Opções globais](#opções-globais)
  - [Comandos](#comandos)
- [Configuração e variáveis de ambiente](#configuração-e-variáveis-de-ambiente)
  - [Variáveis de ambiente](#variáveis-de-ambiente)
  - [Preferências persistidas (`~/.tico/config.json`)](#preferências-persistidas-ticoconfigjson)

---

## API HTTP

O daemon escuta em `http://127.0.0.1:8000` por padrão e expõe o esquema
OpenAPI interativo em `http://127.0.0.1:8000/docs`.

### Autenticação e fronteira de confiança

- **Loopback (`127.0.0.1`, `::1`, `localhost`)**: sem autenticação por padrão
  (protegido contra DNS rebinding via validação do header `Host`). Use
  `tico serve --auth` para exigir token mesmo em loopback.
- **Fora de loopback (ex.: `0.0.0.0`)**: o token Bearer é obrigatório e não
  pode ser desligado (`--no-auth` é recusado). Envie:

```http
Authorization: Bearer <token>
```

`GET /health` é sempre público para que clientes possam confirmar que há um
daemon Tico escutando na porta e verificar se `auth_required` é `true`.

### Endpoints

| Método | Caminho | Descrição |
| --- | --- | --- |
| `GET` | `/health` | Sonda pública de identidade (`service`, `version`, `auth_required`) |
| `GET` | `/api/status` | Resumo de hardware, estado do runtime local, progresso de download e status dos provedores |
| `GET` | `/api/catalog` | Catálogo curado de GGUF com planos anti-swap para esta máquina |
| `GET` | `/v1/models` | Lista de modelos compatível com OpenAI (catálogo local + nuvem configurada) |
| `POST` | `/v1/chat/completions` | Chat completions compatível com OpenAI (streaming SSE ou JSON) |
| `POST` | `/api/local/start` | Inicia o `llama-server` (`model_id`, `auto_download`) |
| `POST` | `/api/local/stop` | Para o `llama-server` e libera memória |
| `GET` | `/api/config` | Configuração pública (chaves mascaradas como booleanos `*_configured`) |
| `PATCH` | `/api/config` | Atualiza preferências persistidas ou define/limpa (`""`) chaves de nuvem |
| `GET` | `/api/conversations` | Lista conversas salvas |
| `POST` | `/api/conversations` | Cria uma conversa (`{"title": "..."}`) |
| `GET` | `/api/conversations/{id}/messages` | Lista mensagens de uma conversa |
| `PATCH` | `/api/conversations/{id}` | Renomeia uma conversa (`{"title": "..."}`) |
| `DELETE` | `/api/conversations/{id}` | Exclui uma conversa |
| `GET` | `/api/rag/documents` | Lista documentos indexados no RAG |
| `POST` | `/api/rag/ingest/text` | Indexa texto bruto (`{"title", "source", "text"}`) |
| `POST` | `/api/rag/ingest/path` | Indexa arquivo ou pasta (`{"path", "recursive": true}`); restrito a `TICO_RAG_ROOTS` quando exposto |
| `DELETE` | `/api/rag/documents/{id}` | Remove um documento indexado |
| `POST` | `/api/rag/search` | Consulta o índice RAG local (`{"query", "top_k": 5}`) |
| `GET` | `/api/devdocs/catalog` | Todos os docsets publicados pelo DevDocs, com `installed` e `too_large`. **Requer internet**: responde `503` `devdocs_offline` caso contrário |
| `GET` | `/api/devdocs/installed` | Docsets indexados localmente, com contagem de documentos e chunks |
| `POST` | `/api/devdocs/index` | Inicia a indexação de um docset (`{"slug"}`); devolve o job. `409` `devdocs_busy` se já houver um |
| `GET` | `/api/devdocs/job` | Progresso do único job de indexação (`phase`, bytes, entradas) |
| `POST` | `/api/devdocs/cancel` | Interrompe o job em andamento; o que já foi indexado permanece |
| `DELETE` | `/api/devdocs/{slug}` | Remove um docset indexado e tudo que ele pôs no índice |

### Chat completions (`/v1/chat/completions`)

Aceita os campos padrão da OpenAI (`model`, `messages`, `stream`,
`temperature`, `top_p`, `max_tokens`, além de parâmetros extras repassados ao
motor) e extensões opcionais do Tico:

| Campo | Tipo | Padrão | Descrição |
| --- | --- | --- | --- |
| `model` | `string` | `"auto"` | `"auto"`, um ID do catálogo (ex.: `"qwen2.5-7b-q4"`), ou destino com prefixo (`local/...`, `groq/...`, `gemini/...`, `openrouter/...`) |
| `mode` | `"auto" \| "local" \| "cloud_free"` | `null` | Sobrescreve o modo de roteamento nesta requisição (também aceito no header `X-Tico-Mode`; precedência: `mode` no corpo → `X-Tico-Mode` → padrão persistido) |
| `use_rag` | `bool` | `false` | Busca trechos relevantes no índice RAG local antes de gerar |
| `rag_top_k` | `int` (`1..20`) | `4` | Quantidade de trechos RAG injetados quando `use_rag` é `true` |
| `conversation_id` | `string \| null` | `null` | Persiste os turnos do usuário e do assistente na conversa informada no SQLite |
| `use_tools` | `bool` | `false` | Roda o laço de ferramentas no servidor (exige `tools_enabled` na config) |
| `interactive` | `bool` | `false` | Só em streaming: emite evento de aprovação para vereditos `ask` em vez de negar headless |
| `language` | `str` | `null` | Locale de quem chama (`pt-BR`, `en`). Declara a língua da resposta em vez de deixar o modelo deduzir |
| `reasoning_effort` | `"none" \| "low" \| "medium" \| "high" \| null` | `null` | Sobrescreve o esforço de raciocínio nesta requisição (padrão em `reasoning_effort` da config). Controla o orçamento de pensamento e `chat_template_kwargs.enable_thinking` em modelos híbridos (ex.: Qwen3) |
| `thinking_budget` | `int \| null` (`>= 0`) | `null` | Teto explícito de tokens de raciocínio para o guarda de orçamento em streaming (`0` desativa o limite) |
| `auto_compact` | `bool \| null` | `null` | Sobrescreve a compactação automática de contexto preservando KV-cache (`auto_compact_context` na config) |

Exemplo com `curl`:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Tico-Mode: local" \
  -d '{
    "model": "auto",
    "messages": [{"role": "user", "content": "Resuma nossa política de reembolso"}],
    "use_rag": true,
    "rag_top_k": 4
  }'
```

### Headers de roteamento e metadados da resposta

Toda resposta de `/v1/chat/completions` envia headers HTTP para que clientes
OpenAI padrão possam inspecionar o roteamento sem precisar ler campos extras no
JSON:

| Header | Exemplo | Significado |
| --- | --- | --- |
| `X-Tico-Provider` | `local` / `groq` / `gemini` / `openrouter` | Motor que produziu a resposta |
| `X-Tico-Model` | `qwen2.5-7b-q4` | Identificador exato do modelo usado |
| `X-Tico-Mode` | `auto` / `local` / `cloud_free` | Modo de roteamento efetivo |
| `X-Tico-Fallback` | `true` / `false` | Indica se houve fallback após falha ou `429` de um provedor anterior |

Além disso, o Tico inclui um objeto `tico` (com `provider`, `model`, `mode`,
`fallback_used`, `attempts`, `latency_ms`) — e `rag_sources` quando o RAG
encontrou trechos — no corpo JSON da resposta (ou no primeiro chunk SSE `data:`
quando `stream: true`). Quando o modelo emite blocos `<think>...</think>` ou
`reasoning_content` nativo, o Tico os separa em `delta.reasoning_content`
(streaming) ou `message.reasoning_content` (síncrono), mantendo `content`
limpo. Quando a compactação de contexto é acionada, o Tico envia `tico_context`
(no corpo JSON ou como evento SSE `data:` próprio) com `before_tokens`,
`after_tokens`, `folded_tool_results`, `dropped_turns` e `ctx_size`.

### Uso de ferramentas (host MCP)

Com `tools_enabled` ligado na config, uma requisição com `use_tools: true` roda
o laço no servidor: o Tico anuncia as ferramentas ao modelo, executa cada
chamada sob a política de permissão e repete até o modelo responder (ou até
`tool_max_iterations`, quando força uma resposta só em texto). Precisa do SDK
do MCP: `pip install 'tico-llm[tools]'`.

As ferramentas vêm de duas fontes:

- **Nativas** (provedor `tico`): `rag_search` (seus documentos) e `search_docs`
  (docs offline do DevDocs, indexados com `tico tools index-docs`). Quando
  `tool_fs_roots` está definido, surgem quatro ferramentas de arquivo —
  `read_file`, `list_directory`, `find_file` (acha um arquivo pelo nome) e
  `search_text` (grep somente leitura no workspace, ranqueando definições de
  código antes de `tests/` e `docs/`) — cada uma confinada a essas raízes. Sem
  raízes elas não aparecem: sem
  um caminho longo) — cada uma confinada a essas raízes. Sem raízes elas não
  existem: nenhum acesso ao sistema de arquivos, o padrão seguro. Não precisam de
  Node nem de servidor externo.
- **Servidores MCP** listados em `mcp_servers`; cada um sobe por stdio e suas
  ferramentas ganham o namespace `<servidor>-<ferramenta>`.

**Política de permissão.** Cada chamada é classificada `read` / `write` /
`exec` pelo nome e resolvida em `allow` / `ask` / `deny`:

- `read` → `allow`; `write` e `exec` → `ask`.
- `ask` vira um diálogo quando `interactive: true` no streaming; caso contrário
  (headless) é negada, salvo se a ferramenta estiver como `allow` em
  `tool_overrides`.
- Com `tool_fs_roots` definido, qualquer argumento de caminho fora das raízes é
  negado, inclusive leitura.
- As decisões são gravadas em `tool_audit.log` no diretório de dados.

**Eventos de streaming.** Com `stream: true`, o corpo SSE traz um evento por
chamada de ferramenta antes da resposta final:

```
data: {"tico_tool_step": {"tool": "fs-read_file", "access": "read", "permission": "allow", "executed": true, ...}}
data: {"tico_tool_approval": {"id": "ab12…", "tool": "fs-write_file", "access": "write", "reason": "...", "arguments_keys": ["path"]}}
data: {"choices": [{"delta": {"content": "..."}}], "tico": {...}}
data: [DONE]
```

Uma requisição não-streaming retorna o corpo final com um array
`tico_tool_steps`. O cabeçalho `X-Tico-Tools: true` marca uma resposta do laço.

**Aprovar uma ferramenta (interativo).** Ao receber um evento
`tico_tool_approval`, permita ou negue:

```bash
curl -s http://127.0.0.1:8000/v1/tool_approvals/ab12... \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

O laço retoma com a decisão. Desconexão do cliente ou 120 s de espera negam a
chamada pendente.

### Respostas de erro

Erros de domínio lançados por `tico_llm.core` retornam um `detail` estruturado
para que interfaces traduzam ou tratem falhas por código estável:

```json
{
  "detail": {
    "code": "model_not_downloaded",
    "message": "Still downloading qwen2.5-7b-q4 (42% done). Weights load automatically once the download finishes."
  }
}
```

| Código | Status HTTP | Significado |
| --- | --- | --- |
| `tico_error` | `400` / `403` / `503` | Erro genérico do core ou código de fallback (inclui `403` quando `POST /api/rag/ingest/path` aponta para fora de `TICO_RAG_ROOTS` em daemon exposto) |
| `devdocs_offline` | `503` | Não foi possível alcançar o catálogo do DevDocs. É o único recurso do Tico que exige internet |
| `devdocs_busy` | `409` | Outro docset já está sendo indexado; roda um job por vez |
| `devdocs_slug` | `400` | A requisição trouxe um slug de docset vazio |
| `runtime_not_ready` | `400` / `503` | O `llama-server` local não está em execução ou ainda está carregando |
| `binary_not_found` | `400` / `503` | Nenhum binário `llama-server` instalado para esta plataforma |
| `model_not_found` | `400` / `503` | O ID de modelo solicitado não existe no catálogo |
| `model_not_downloaded` | `400` / `503` | Os pesos do modelo ainda não estão em disco (ou estão sendo baixados) |

---

## Referência da CLI

### Opções globais

Estas flags vão **antes** do subcomando (`tico [OPÇÕES] COMANDO`):

| Flag | Padrão | Descrição |
| --- | --- | --- |
| `-V`, `--version` | — | Exibe a versão e encerra imediatamente |
| `-v`, `--verbose` | `false` | Logs detalhados e telemetria sempre visível (`TTFT`, `tok/s`) |
| `--color <auto\|always\|never>` | `auto` | Controla a saída de cores ANSI |

Executar `tico` sem subcomando abre a TUI interativa de chat (e sobe o daemon
automaticamente se necessário).

### Comandos

| Comando | Opções e argumentos | Descrição |
| --- | --- | --- |
| `tico doctor` | `--coding`, `--json` | Inspeciona hardware, recomendação anti-swap e status dos provedores |
| `tico catalog` | `--json` | Lista modelos GGUF curados e indica quais cabem sem swap |
| `tico setup [MODELO]` | `-m/--model`, `--with-embeddings`, `--allow-unverified` | Baixa `llama-server` + pesos GGUF e oferece início automático |
| `tico pull <MODEL_ID>` | `--allow-unverified` | Baixa um modelo específico do catálogo (com retomada) |
| `tico mode <MODO>` | `auto \| local \| cloud_free` | Define o modo de roteamento padrão em `config.json` |
| `tico keys` | `--groq`, `--gemini`, `--openrouter` | Salva chaves gratuitas de nuvem em `config.json` |
| `tico serve` | `--host`, `-p/--port`, `--mode`, `--auth/--no-auth` | Sobe o daemon FastAPI (`127.0.0.1:8000` por padrão) |
| `tico stop` | `--host`, `-p/--port`, `--json` | Encerra o daemon local do Tico em execução |
| `tico chat [PROMPT]` | `--url`, `-m/--model`, `--mode`, `--rag`, `--no-autostart`, `--inline`, `--json` | TUI interativa, ou resposta única (aceita entrada via stdin) |
| `tico rag add <CAMINHO>` | `--recursive/--no-recursive` | Indexa arquivo ou pasta no SQLite FTS5 |
| `tico rag list` | `--json` | Lista documentos indexados |
| `tico rag search <CONSULTA>` | `-k/--top-k`, `--json` | Testa busca BM25/híbrida nos documentos indexados |
| `tico tools list` | `--json` | Lista as ferramentas que o modelo pode chamar e sua classe read/write/exec |
| `tico tools index-docs <DB.JSON>` | `--slug` | Indexa um `db.json` do DevDocs na busca de docs offline |
| `tico service install` | `--linger` (Linux) | Registra início automático por usuário |
| `tico service status` | — | Verifica se o início automático está registrado e se o daemon responde |
| `tico service uninstall` | — | Remove o registro de início automático |
| `tico version` | `--json` | Exibe a versão (com o mascote em terminais interativos) |

---

## Configuração e variáveis de ambiente

As configurações são carregadas de `~/.tico/config.json` e sobrescritas por
variáveis de ambiente (ou arquivo `.env` local). Qualquer campo de
`TicoSettings` também aceita o prefixo `TICO_` (por exemplo, `TICO_PORT=8080`).

### Variáveis de ambiente

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `TICO_DATA_DIR` | `~/.tico` | Diretório base para modelos, binários, banco SQLite, logs e config |
| `TICO_HOST` | `127.0.0.1` | Endereço padrão de bind do daemon |
| `TICO_PORT` | `8000` | Porta HTTP padrão do daemon |
| `TICO_LLAMA_HOST` | `127.0.0.1` | Endereço interno de bind do `llama-server` |
| `TICO_LLAMA_PORT` | `8081` | Porta interna do `llama-server` |
| `TICO_EMBED_PORT` | `8082` | Porta interna do servidor de embeddings |
| `TICO_LLAMA_BIN` | `null` | Caminho explícito para um binário `llama-server` próprio |
| `TICO_AUTH_TOKEN` | — | Token Bearer do daemon (prevalece sobre `~/.tico/daemon_token`) |
| `TICO_RAG_ROOTS` | `null` | Lista de raízes autorizadas (separador do SO) para `POST /api/rag/ingest/path` quando exposto |
| `TICO_LANG` | locale do sistema | Idioma da interface: `en` ou `pt-BR` |
| `TICO_REASONING_EFFORT` | `medium` | Esforço padrão de raciocínio (`none`, `low`, `medium`, `high`) |
| `TICO_AUTO_COMPACT_CONTEXT` | `true` | Ativa a compactação automática de contexto preservando KV-cache |
| `GROQ_API_KEY` | — | Chave gratuita da Groq |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | — | Chave gratuita do Google Gemini |
| `OPENROUTER_API_KEY` | — | Chave gratuita do OpenRouter `:free` |

### Preferências persistidas (`~/.tico/config.json`)

| Chave | Padrão | Descrição |
| --- | --- | --- |
| `routing_mode` | `"auto"` | `"auto"`, `"local"` ou `"cloud_free"` |
| `default_local_model` | `null` | ID do catálogo carregado por padrão (`null` = recomendação de hardware) |
| `prefer_coding` | `false` | Prioriza modelos voltados a código na seleção automática |
| `enable_embeddings` | `false` | Habilita embeddings locais opcionais junto ao FTS5 BM25 |
| `groq_api_key` | `null` | Chave da Groq (em texto plano; arquivo `0600` em POSIX) |
| `gemini_api_key` | `null` | Chave do Gemini |
| `openrouter_api_key` | `null` | Chave do OpenRouter |
| `groq_model` | `"llama-3.3-70b-versatile"` | Modelo padrão da Groq |
| `gemini_model` | `"gemini-2.5-flash"` | Modelo padrão do Gemini |
| `openrouter_model` | `"meta-llama/llama-3.3-70b-instruct:free"` | Modelo padrão do OpenRouter |
| `tools_enabled` | `false` | Chave-mestra do uso de ferramentas (host MCP). Desligado = roteador puro |
| `mcp_servers` | `[]` | Servidores MCP a subir: cada um `{name, command, args, env, cwd, enabled}` |
| `tool_overrides` | `{}` | Por ferramenta ou glob → `"allow"`/`"ask"`/`"deny"`; onde mora a pré-autorização |
| `tool_fs_roots` | `null` | Raízes (separadas por `os.pathsep`) que confinam todo tool de arquivo, leitura inclusa |
| `tool_max_iterations` | `6` | Máximo de idas e voltas modelo↔ferramenta antes de forçar resposta em texto |
| `reasoning_effort` | `"medium"` | Esforço padrão de raciocínio (`"none"`, `"low"`, `"medium"`, `"high"`) |
| `auto_compact_context` | `true` | Compacta automaticamente saídas antigas de ferramentas e turnos antes de estourar o `ctx_size` local |
