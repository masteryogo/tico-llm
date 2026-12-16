# Arquitetura do Tico

Este documento é para quem vai mexer no Tico, não para quem vai usá-lo.

- Quer instalar e usar o Tico? Veja o [Guia do usuário](guia-do-usuario.md).
- Precisa de payloads da API, flags da CLI ou variáveis de ambiente? Veja a [Referência técnica](referencia.md).

*[Read in English](architecture.md)*

Ele descreve decisões e as razões por trás delas. Onde a razão tiver
envelhecido, a decisão provavelmente está errada — diga isso num pull request,
em vez de contorná-la.

## Sumário

- [A restrição da qual tudo decorre](#a-restrição-da-qual-tudo-decorre)
- [Formato do sistema](#formato-do-sistema)
- [Pacotes](#pacotes)
- [Superfície HTTP](#superfície-http)
- [Decisões que vale conhecer](#decisões-que-vale-conhecer)
- [Convenções](#convenções)
- [Desenvolvimento e release](#desenvolvimento-e-release)

---

## A restrição da qual tudo decorre

O Tico mira um notebook com 4–8 GB de RAM utilizável, sem Docker, sem toolkit
CUDA e sem orçamento. Toda escolha abaixo decorre disso, e a maioria delas
estaria errada numa estação de trabalho.

> [!IMPORTANT]
> **Um modelo que faria swap é reportado, não lançado.** Recusar é uma
> funcionalidade. Nas máquinas para as quais o Tico existe, lançar assim mesmo
> não produz uma resposta lenta — produz um computador que para de responder
> até o usuário reiniciar à força.

---

## Formato do sistema

```mermaid
flowchart TD
    CLI["CLI / Textual TUI (Python)"] -->|HTTP| Daemon["Daemon (FastAPI · 127.0.0.1:8000 · compatível com OpenAI)"]
    Desktop["App desktop (Tauri v2 + React)"] -->|HTTP| Daemon
    Daemon --> Router["HybridRouter (local / auto / cloud_free)"]
    Daemon --> SQLite["SQLite + FTS5 (conversas + índice RAG)"]
    Router --> Local["llama-server (GGUF local)"]
    Router --> Cloud["Provedores Cloud Free (Groq, Gemini, OpenRouter)"]
```

**O daemon é a única coisa que guarda estado.** As duas interfaces são
clientes, e nenhuma consegue fazer nada que a API HTTP não faça. É isso que
permite à TUI e ao app desktop discordarem sobre apresentação sem discordarem
sobre comportamento — e é por isso que uma funcionalidade adicionada a uma e
não à outra é um defeito na API do daemon, não uma porta faltando.

---

## Pacotes

### `tico_llm/core` — o daemon e tudo de que ele precisa

| Módulo | Responsabilidade |
| --- | --- |
| `config.py` | Modelo de configurações unindo padrões, `~/.tico/config.json` e variáveis `TICO_*` / provedores. |
| `errors.py` | Exceções tipadas do core com campo `code` estável e `describe()` nunca vazio. |
| `locale.py` | Resolução do idioma ativo (`TICO_LANG` → locale do sistema). |
| `hardware.py` | Detecção de RAM / CPU / GPU multiplataforma. A entrada de toda decisão de dimensionamento. |
| `catalog.py` | Catálogo curado de GGUF e o planejador de execução sem swap (1B a 32B+). |
| `local_runtime.py` | Baixa, verifica e supervisiona o `llama-server` nativo (além de `/tokenize` e `active_ctx_size`). |
| `reasoning.py` | Controle de `reasoning_effort`/`thinking_budget`, flags de hybrid thinking, parser incremental de `<think>` e guarda de orçamento. |
| `context.py` | Gestor de janela de contexto: truncamento dinâmico head+tail de ferramentas e compactação em dois estágios preservando o KV-cache. |
| `router.py` | O roteador híbrido: `local`, `auto`, `cloud_free`, com rotação em `429` e fallback local. |
| `providers.py` | As três camadas gratuitas de nuvem sob uma única interface no formato OpenAI. |
| `server.py` | A aplicação FastAPI e toda a superfície HTTP. |
| `storage.py` | Persistência SQLite + FTS5 para conversas e o índice RAG. |
| `rag.py` | Recuperação local: BM25 sobre FTS5, embeddings opcionais, sem PyTorch. |
| `service.py` | Definições de início automático por usuário (systemd user unit, LaunchAgent, chave `Run` no Windows). |
| `verify.py` | Verificação de integridade de cada byte baixado. |
| `auth.py` | Tokens bearer, exigidos só quando o daemon sai do loopback. |
| `fsguard.py` | Confinamento para endpoints que recebem caminhos do chamador. |
| `winjob.py` | Job Objects do Windows, para que uma queda não deixe o `llama-server` órfão. |

### `tico_llm/tools` — loop agêntico local e host MCP

`loop.py` conduz o loop modelo ↔ ferramentas com autocorreção guiada por schema,
proteção anti-loop contra chamadas duplicadas, remoção de `<think>` entre turnos
e compactação automática de contexto. `native.py` fornece as ferramentas nativas
somente leitura (`rag_search`, `search_docs`, além de `read_file`,
`list_directory`, `find_file` e `search_text` ranqueado confinados a
`tool_fs_roots`). `policy.py`, `registry.py`, `git.py` e `mcp_client.py`
aplicam permissões, auditoria, inspeção Git somente leitura e servidores MCP
externos via stdio.

### `tico_llm/cli` — o terminal

`main.py` é o ponto de entrada Typer; `tui_app.py` é a interface Textual e
`chat_ui.py` a camada de renderização sob ela. `i18n.py` guarda os dois
idiomas, `theme.py` as cores e o wordmark, `stream_pacing.py` o streaming em
blocos e `daemon_entry.py` o ponto de entrada `tico-daemon` sem console.

### `desktop/` — o aplicativo

React + TypeScript em `src/`, uma casca Tauri fina em `src-tauri/`. O lado
Rust faz o que um navegador não pode: encontrar e supervisionar o processo do
daemon. São ~500 linhas e devem continuar assim — lógica que escorrega para o
Rust deixa de ser testável pela suíte do desktop e deixa de ser compartilhada
com a CLI.

---

## Superfície HTTP

```text
GET    /health
GET    /api/status
GET    /api/catalog
GET    /v1/models
POST   /v1/chat/completions          ← compatível com OpenAI, streaming
POST   /api/local/start
POST   /api/local/stop
GET    /api/config
PATCH  /api/config
GET    /api/conversations
POST   /api/conversations
GET    /api/conversations/{id}/messages
PATCH  /api/conversations/{id}
DELETE /api/conversations/{id}
GET    /api/rag/documents
POST   /api/rag/ingest/text
POST   /api/rag/ingest/path
DELETE /api/rag/documents/{id}
POST   /api/rag/search
```

`/v1/chat/completions` ser compatível com OpenAI não é cortesia: significa que
qualquer cliente existente funciona contra o Tico sem alteração. Por isso os
metadados de roteamento viajam sempre em cabeçalhos HTTP (`X-Tico-Provider`,
`X-Tico-Model`, `X-Tico-Mode`, `X-Tico-Fallback`) para SDKs padrão, enquanto
clientes ricos (TUI, app desktop) também podem ler o objeto `tico` opcional
anexado ao corpo JSON ou ao primeiro chunk SSE.

Veja a [Referência técnica](referencia.md#api-http) para esquemas de
requisição, headers e payloads de erro.

---

## Decisões que vale conhecer

### Dimensionamento é medido, nunca suposto

`hardware.py` lê RAM total e disponível, recursos da CPU (AVX2/AVX-512) e VRAM
da GPU. `catalog.py` transforma isso num plano: qual modelo, quantas camadas
na GPU, quantas threads de CPU, qual tamanho de contexto e qual quantização do
cache KV. O plano é reportado antes de ser executado — é o que o `tico doctor`
imprime.

**RAM disponível, não total.** Total é o que a máquina tem; disponível é o que
o usuário ainda não está usando. Dimensionar contra o total é como se produz
um modelo que cabe numa máquina vazia e faz swap na real.

### Três guardas sobre os bytes baixados

O Tico baixa um executável e pesos de vários gigabytes, e então os executa. O
`verify.py` aplica, nesta ordem:

1. **Digests fixados** — um `ModelSpec` carrega um SHA-256 conhecido e um
   commit SHA fixado em `hf_revision`.
2. **Digests da origem** — o HuggingFace serve o SHA-256 do objeto LFS no
   cabeçalho `X-Linked-Etag`; ele é comparado com o que foi de fato escrito.
3. **Confiança no primeiro uso** — binários não têm checksum publicado, então
   o digest do primeiro download vai para `bin/manifest.json`, e um download
   posterior que divirja é **reportado em vez de executado em silêncio**.

A terceira é mais fraca que as duas primeiras, e diz isso. Não é teatro de
segurança: ela converte uma substituição silenciosa numa visível.

### O harness de raciocínio e agentes é feito para janelas pequenas

Modelos locais pequenos (1B–8B em máquinas de 4–16 GB) falham de forma diferente
de modelos frontier na nuvem: estouram `ctx_size` depois de duas saídas longas
de ferramenta, ficam presos em loops de `<think>` sem fechar ou repetem a mesma
chamada de ferramenta com erro até gastar todas as iterações. O harness do Tico
ataca esses modos de falha diretamente (baseado na referência externa em
[`docs/research/frontier-apis/`](research/frontier-apis/README.md)):

- **Raciocínio separado e com orçamento (`core/reasoning.py`)** — o
  `ThinkingStreamParser` separa blocos `<think>...</think>` e deltas nativos de
  `reasoning_content` do texto visível, limita o pensamento a uma fração segura
  (35%) de `ctx_size` via `reasoning_effort` / `thinking_budget`, e remove
  blocos `<think>` de turnos anteriores do histórico do loop para não inflar
  iterações seguintes. Modelos híbridos como Qwen3 recebem
  `chat_template_kwargs.enable_thinking` automaticamente.
- **Compactação preservando o KV-cache (`core/context.py`)** — o
  `ContextBudgetManager` trunca saídas longas preservando início (65%) + fim
  (35%), dobra `tool_result` antigos primeiro (Estágio 1) e só descarta pares
  atômicos antigos `assistant(tool_calls) + tool` se o uso ainda passar de 75%
  do `ctx_size` (Estágio 2). Ele **nunca modifica a mensagem `system` inicial**,
  mantendo o prefixo do KV-cache do `llama-server` aquecido entre iterações.
- **Execução de ferramentas com guardrails (`tools/loop.py`, `tools/native.py`)** —
  argumentos obrigatórios ausentes retornam erro estruturado com as chaves
  esperadas para autocorreção; chamadas idênticas repetidas são interceptadas
  pelo detector anti-loop; `search_text` ranqueia definições em código-fonte
  antes de `tests/` e `docs/`; e erros de diretório informam as pastas raiz em
  `tool_fs_roots`.

### A autenticação é condicional, e isso é deliberado

No loopback, o chamador já é um usuário local que pode ler aqueles arquivos de
qualquer jeito, então exigir um token seria cerimônia. `require_auth_for_host`
codifica a regra real: **vincular a um endereço fora do loopback exige um
token.** O token vive num arquivo `0600` no diretório de dados, então ele não
transita por argv nem pelo ambiente por padrão.

`fsguard.py` segue o mesmo formato: `POST /api/rag/ingest/path` continua
permissivo no loopback e confina leituras a `TICO_RAG_ROOTS` quando o daemon é
exposto. Os dois módulos codificam "quem já pode fazer isso?" em vez de uma
política achatada.

### Não dá para confiar que o Windows faça a limpeza

O `llama-server` mantém gigabytes residentes. No POSIX, um pai que morre o
deixa reparentado mas alcançável, e a varredura por PID registrado em
`local_runtime` o recolhe. No Windows não existe essa relação: mate o daemon
de forma suja — queda, Gerenciador de Tarefas, desligamento forçado — e o
`llama-server` simplesmente sobrevive, prendendo aquela RAM até alguém notar.

A varredura o pega, mas só na *próxima* inicialização. Numa máquina de 4 GB, o
intervalo é precisamente a falha que o Tico existe para evitar. Por isso o
`winjob.py` atribui cada filho a um Job Object do Windows com
`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`: o kernel impõe a limpeza, quer o
processo saia, quebre ou seja morto. **Nenhum código nosso precisa rodar.** É
essa a propriedade que vale ter.

### O início automático usa a chave `Run`, não o agendador

O agendador pode ser recusado de saída por política de grupo ou MDM, com um
erro que culpa permissões que o usuário aparenta ter. `HKCU\...\Run` é a
colmeia do próprio usuário e não pode ser recusada desse jeito.

O preço é declarado em vez de escondido: a chave `Run` não reinicia o daemon
depois de uma queda, o que o agendador fazia. Ele também tomava isso de volta
em parte, encerrando tarefas com `TerminateProcess` e deixando o
`llama-server` órfão — veja acima.

O `tico-daemon` é um ponto de entrada separado sob `[project.gui-scripts]`,
para que o Windows o lance no subsistema GUI e nenhuma janela de console
pisque a cada login. Esse subsistema não entrega fluxos padrão ao processo,
então o ponto de entrada redireciona `stdout`/`stderr` para
`~/.tico/logs/daemon.log` antes de importar qualquer coisa que registre logs —
com buffer de linha, para que um travamento não engula as linhas que o
explicam, e em modo de anexação, para que um reinício não apague a queda.

---

## Convenções

### Nomes descrevem papéis, não valores

`--accent`, não `--cobalt`. `--radius-panel`, não `--radius-md`. `.icon-btn`,
não `.theme-toggle`. Um nome atado ao seu valor atual vira mentira na primeira
vez em que o valor muda, e a renomeação nunca acontece.

### Alinhamento é por papel, não por hex

O desktop fixa `#0f766e`; o terminal mantém o nome ANSI `cyan`. Fixar truecolor
num terminal sobrepõe o esquema do próprio usuário e briga com fundos claros.
Mesmo papel, mecanismo diferente, de propósito.

### Os dois idiomas, com guarda

Toda string visível ao usuário vive em `i18n.py` (CLI) ou `i18n.ts` (desktop).
O `copyKeysAreUsed.test.mjs` varre em busca de chaves declaradas e nunca
usadas — uma chave órfã passa na paridade EN/PT enquanto seu gêmeo cravado
está no JSX, o que é pior que uma chave faltando, porque uma chave faltando
não compila.

A lista de exceções dele se autopolicia: uma entrada afirma que uma chave não
pode ser encontrada pela varredura, e uma vez que a chave *é* encontrada, a
afirmação é falsa e a entrada tem de sair. Caso contrário, a lista para de
nomear exceções conhecidas e passa a nomear o que ninguém conferiu.

### Contraste é conferido, não revisado

O `contrast.test.mjs` calcula as razões WCAG a partir da luminância relativa
sRGB para os pares de tokens que importam, nos dois temas. Cor escolhida a
olho é cor que ninguém mediu.

---

## Desenvolvimento e release

```bash
uv sync --all-extras
uv run pytest -q
uv run ruff check tico_llm tests scripts
uv run python scripts/check_version_sync.py

cd desktop
npm ci && npm run typecheck && npm run lint && npm test && npm run build
cd src-tauri && cargo test --lib
```

Os testes rodam sob `TICO_LANG=en` na CI para que nenhuma asserção dependa do
idioma do runner — mas a suíte passa em `pt-BR` também, e uma mudança que
quebra um idioma quebra o produto para metade dos seus usuários.

**A versão mora em seis arquivos**, dois deles lockfiles, porque o projeto é
um pacote dentro do seu próprio grafo de dependências. O
`scripts/check_version_sync.py` é a guarda; a CI o roda. Não altere na mão
torcendo para dar certo.

### Publicando uma release

Taguear `v*` é o único gatilho — a tag é a decisão de release, e é a ela que o
upload para o PyPI e o GitHub Release se prendem. O workflow cria um único
rascunho, compila os instaladores em três plataformas dentro dele, e publica
somente depois que todos chegaram. Uma release publicada antes de a matriz
terminar é uma página de download que mente.
