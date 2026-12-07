# PocketLLM

IA local leve para **qualquer PC (inclusive 4–8 GB de RAM)** com **orçamento zero** e sem Docker obrigatório.

## Arquitetura

- **Daemon local (`pocketllm/core/server.py`):** FastAPI OpenAI-compatible em `http://127.0.0.1:8000/v1`
- **Runtime nativo (`pocketllm/core/local_runtime.py`):** gerencia `llama-server` pré-compilado (CPU/Vulkan/CUDA/Metal) com download automático do binário e dos modelos GGUF
- **Anti-Swap (`pocketllm/core/hardware.py` + `catalog.py`):** detecta RAM, CPU (AVX2/AVX-512) e GPU/iGPU; escolhe o maior modelo seguro (1B a 32B+), trava `ctx_size` e quantiza o KV cache (`Q8_0`/`Q4_0` com Flash Attention) para evitar *swap*
- **Roteador híbrido transparente (`pocketllm/core/providers.py` + `router.py`):**
  - `local` (*Offline 100% local*)
  - `auto` (*Automático*: usa Cloud Free quando disponível e cai para o LLM local)
  - `cloud_free` (*Groq -> Gemini -> OpenRouter `:free`* com rotação automática em `429` e fallback para local)
  - Toda resposta indica qual motor respondeu via headers `X-PocketLLM-*` e objeto `pocketllm`
- **Persistência + RAG local leve (`pocketllm/core/storage.py` + `rag.py`):** SQLite + FTS5 (BM25 com suporte a acentuação) + embeddings opcionais via `llama-server` (sem PyTorch)
- **Interfaces:** CLI em Typer + Rich (`pocketllm/cli/main.py`) e App Desktop leve em **Tauri v2 + React** (`desktop/`)

## Instalação (Windows PowerShell)

```powershell
# Criar ambiente virtual e instalar o pacote (com uv ou pip)
uv venv .venv
.\.venv\Scripts\Activate.ps1
uv pip install -e ".[docs,dev]"
```

## Uso rápido (CLI)

```powershell
# 1. Diagnosticar hardware e ver recomendacao anti-swap
pocketllm doctor

# 2. Ver catalogo completo e quais modelos cabem sem swap
pocketllm catalog

# 3. Baixar llama-server nativo + modelo GGUF recomendado para esta maquina
pocketllm setup

# 4. (Opcional) Configurar chaves gratuitas (Groq, Gemini, OpenRouter :free)
pocketllm keys --groq "gsk_..." --gemini "AIza..." --openrouter "sk-or-..."

# 5. (Opcional) Indexar documentos locais no RAG (SQLite FTS5)
pocketllm rag add .\meus-docs

# 6. Iniciar daemon OpenAI-compatible em http://127.0.0.1:8000
pocketllm serve

# 7. Conversar pelo terminal (em outro PowerShell)
pocketllm chat --rag
```

## Tico, o mascote

<img src="mascot/assets/tico.png" width="320" alt="Tico, o mascote do PocketLLM">

**Tico** é um núcleo de IA do tamanho de um tico: pensa no seu próprio PC e só
chama a nuvem quando precisa. Ele é um seixo de bolso desenhado em Block
Elements (`U+2580–U+259F`), então aparece igual no terminal e nos assets:

```
 ▄▄▄     ▄▄▄     ▄▄▄
██ ██   ██▄██   █   █
 ▀▀▀     ▀▀▀     ▀▀▀
parado  pensando  pronto
```

Ele aparece em `pocketllm version`, com espaço em volta. No cabeçalho do chat
não: três linhas de blocos espremidas ao lado de texto se fundem num borrão na
fonte do terminal, e um borrão cumprimenta pior que nada. Lá o cabeçalho é uma
linha só.

A fonte é `mascot/tico.html` (poses + loop). Para regerar os assets:

```powershell
node scripts/render.mjs --input mascot/tico.html --name tico `
  --out mascot/assets --selector ".stage" --duration 4600 `
  --fps 12 --scale 2 --hero 5 --formats png,gif,mp4
```

## Sessão de chat no terminal

A sessão interativa usa uma TUI em fluxo: a resposta não vem dentro de uma caixa,
mas marcada na margem (`▌`). O cabeçalho é uma linha. O composer fica fixo no
rodapé — status line, régua e `❯` desenhados juntos — e se apaga ao enviar,
então o transcript guarda uma linha por turno:

```
PocketLLM v0.1.0 • /help para comandos

❯ o que é quantização q4?

▌ Quantização q4 guarda cada peso em cerca de 4 bits em vez de 16, o que reduz
  a memória para aproximadamente um quarto ao custo de um pouco de qualidade.

modo auto • ● qwen2.5-3b-q4 • ctx 12% • ○ RAG off
──────────────────────────────────────────────────────────────────────────────
❯
```

Enquanto a resposta não começa, o indicador nomeia a etapa em curso em vez de
um "processando" genérico:

```
▌ Conectando ao daemon… (0.2s)
  └ http://127.0.0.1:8000
▀ Roteando (auto)… (0.7s)
  └ escolhendo motor • Ctrl+C interrompe
▐ Carregando modelo qwen2.5-3b-q4… (1.9s)
  └ local • Ctrl+C interrompe
```

A linha de telemetria (`TTFT`, `tok/s`) só aparece quando o turno fugiu do
esperado — fallback, provedor de nuvem, interrupção ou espera acima de 10s.
Para vê-la sempre, use `pocketllm -v chat`.

| Atalho | O que faz |
| --- | --- |
| `↑` / `↓` | Navega o histórico de mensagens (persistido em `~/.pocketllm/chat_history`) |
| `/` | Abre o menu de comandos com autocompletar |
| `@` | Completa caminhos de arquivo (útil com `/rag add`) |
| `\` no fim da linha | Continua a mensagem na linha seguinte |
| `Ctrl+C` | Interrompe a geração em andamento, sem encerrar a sessão |
| `Ctrl+D` ou `/sair` | Encerra a sessão |

A status line mostra `ctx N%` — quanto da janela de contexto a conversa já
ocupa. Ela fica amarela a partir de 70% e vermelha a partir de 90%, antes de a
conversa começar a perder o próprio início. Use `/new` para recomeçar.

Digite `/help` dentro da sessão para a lista completa de comandos.

## App Desktop (Tauri v2 + React)

Pré-requisitos no Windows: Node.js 20+, Rust (`stable-x86_64-pc-windows-msvc`), Visual Studio C++ Build Tools (`link.exe`) e WebView2.

```powershell
cd desktop
npm install
npm run tauri dev
```

## Testes e Lint

```powershell
pytest
ruff check pocketllm tests
```
