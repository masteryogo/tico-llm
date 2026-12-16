# Tico

**Rode um LLM de verdade no computador que você já tem.** O Tico
dimensiona o modelo pela RAM livre para nunca cair em swap, serve tudo atrás de
uma API compatível com a OpenAI, e só recorre às camadas gratuitas de nuvem se
você deixar.

[![CI](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml/badge.svg)](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

[![Docs Português](https://img.shields.io/badge/DOCS-Portugu%C3%AAs-0f766e?style=for-the-badge&labelColor=2d2d2d)](docs/guia-do-usuario.md)
[![English Docs](https://img.shields.io/badge/DOCS-English-0f766e?style=for-the-badge&labelColor=2d2d2d)](README.md)

## Documentação

| Guia | Público | O que cobre |
| --- | --- | --- |
| **[Guia do usuário](docs/guia-do-usuario.md)** ([EN](docs/user-guide.md)) | Usuários finais | Instalação, modos de roteamento, app desktop, RAG, arquivos locais, solução de problemas |
| **[Referência técnica](docs/referencia.md)** ([EN](docs/reference.md)) | Integradores e devs | API HTTP, headers, códigos de erro, flags da CLI, variáveis de ambiente |
| **[Arquitetura](docs/arquitetura.md)** ([EN](docs/architecture.md)) | Contribuidores | Formato do sistema, harness de raciocínio e agentes, decisões de projeto, convenções, processo de release |
| **[Pesquisa de APIs Frontier](docs/research/frontier-apis/README.md)** | Contribuidores e pesquisadores | Referência externa sobre OpenAI, Anthropic, Gemini e Qwen que guiou o harness local do Tico |
| **[Contribuindo](CONTRIBUTING.md)** | Contribuidores | Ambiente dev, testes, toolchains Rust no Windows, i18n, adição de modelos |
| **[Segurança](SECURITY.md)** | Operadores e pesquisadores | Fronteiras de confiança, hardening, reporte de vulnerabilidades |

---

## Por que o Tico existe

Quase todo guia de "rodar LLM local" pressupõe uma workstation. O Tico
pressupõe o contrário: um notebook com 4–8 GB de RAM utilizável, sem Docker,
sem CUDA Toolkit e com orçamento zero. Ele mede o que a máquina realmente tem e
escolhe o maior modelo que cabe **com o sistema operacional ainda respirando**.

> [!IMPORTANT]
> **Garantia anti-swap.** O Tico mede a RAM disponível (não a total), recursos
> de CPU (AVX2/AVX-512) e VRAM da GPU, trava o `ctx_size` e quantiza o KV cache
> (`Q8_0`/`Q4_0` com Flash Attention) para o modelo caber num orçamento seguro.
> **Um modelo que paginaria para disco é reportado, não executado.**

- **Sem Docker, sem toolchain.** Baixa um binário `llama-server` pré-compilado
  para a sua plataforma e backend (CPU / Vulkan / CUDA / Metal), mais os pesos
  GGUF. Builds CUDA já trazem o cuDART correspondente, dispensando o Toolkit.
- **Sua máquina primeiro, nuvem só se você pedir.** `local` nunca sai do
  dispositivo. `auto` e `cloud_free` tentam as camadas gratuitas configuradas
  (Groq → Gemini → OpenRouter `:free`, rotacionando em `429`) e sempre voltam
  ao `local` como contingência. Sem chaves de nuvem configuradas, o Tico fica
  100% local. Toda resposta diz qual motor respondeu.
- **RAG sem PyTorch.** SQLite FTS5 com BM25 (com suporte a acentuação), mais
  embeddings opcionais servidos pelo próprio `llama-server`.

---

## Instalação

Requer **Python 3.11+**. Funciona em Linux, macOS e Windows.

```bash
pipx install tico-llm          # recomendado: isolado e no seu PATH
uv tool install tico-llm       # o mesmo, com uv
pip install tico-llm           # ou direto no ambiente atual
```

Para leitura de PDF, use o extra `docs`: `pipx install "tico-llm[docs]"`.

Para experimentar sem instalar nada permanente:

```bash
uvx --from tico-llm tico doctor
```

Em seguida, rode a configuração guiada:

```bash
tico setup
```

O `tico setup` vai:
1. Medir o hardware (RAM disponível, recursos de CPU, VRAM) e calcular o orçamento anti-swap.
2. Baixar o binário `llama-server` compatível e registrar seu digest SHA-256.
3. Baixar e verificar os pesos GGUF recomendados (com retomada).
4. Opcionalmente registrar o início automático do daemon no login.

### App desktop

Os instaladores para Linux, macOS e Windows são anexados a cada
[release](https://github.com/masteryogo/tico-llm/releases). O app é uma casca
Tauri v2 + React em volta do daemon e **não** embute Python, então instale o
CLI acima e rode `tico setup` antes.

> [!NOTE]
> Os instaladores ainda não são assinados digitalmente, então o SmartScreen do
> Windows (*Mais informações* → *Executar assim mesmo*) e o Gatekeeper do macOS
> (botão direito → *Abrir*) vão avisar na primeira execução.

### A partir do código-fonte

```bash
git clone https://github.com/masteryogo/tico-llm.git
cd tico-llm
uv venv && uv pip install -e ".[docs,dev]"
```

---

## Começo rápido

```bash
tico doctor     # o que esta máquina aguenta, e por quê
tico setup      # baixa o llama-server + o GGUF recomendado
tico            # comece a conversar (ele sobe o daemon sozinho)
```

Sem argumentos, `tico` abre a TUI interativa e inicia o daemon automaticamente,
então você não precisa de um segundo terminal. Para uma pergunta única ou
entrada via pipe:

```bash
tico chat "explique quantização q4 em duas frases"
cat erro.log | tico chat "o que causou este erro?"
```

### Comandos da CLI

| Comando | O que faz |
| --- | --- |
| `tico` / `tico chat [prompt]` | TUI interativa, ou resposta única (aceita stdin) |
| `tico doctor` | Relatório de hardware, recomendação anti-swap, status dos provedores |
| `tico catalog` | Todos os modelos curados e quais cabem sem swap |
| `tico setup [modelo]` | Baixa o binário do runtime e os pesos |
| `tico pull <modelo>` | Baixa um modelo específico (com retomada e verificação SHA-256) |
| `tico mode <auto\|local\|cloud_free>` | Define o modo de roteamento padrão |
| `tico keys --groq ... --gemini ... --openrouter ...` | Salva chaves gratuitas de nuvem |
| `tico serve` | Sobe o daemon compatível com OpenAI |
| `tico service install\|status\|uninstall` | Gerencia o início automático por usuário |
| `tico rag add <caminho>` | Indexa arquivos ou pastas no RAG local |
| `tico rag list` / `tico rag search <consulta>` | Inspeciona e consulta o índice RAG local |
| `tico version` / `tico --version` / `-V` | Exibe a versão e encerra |

Veja a [Referência técnica](docs/referencia.md#referência-da-cli) para todas
as flags e opções.

---

## Início automático

O `tico setup` oferece o registro do início automático no final, então você
roda o setup uma vez só e o Tico passa a estar sempre disponível. Também dá
para gerenciar depois:

```bash
tico service install     # sobe a cada login
tico service status      # registrado? respondendo?
tico service uninstall   # desfaz
```

O Tico instala um **agente de usuário**, não um serviço de sistema: o daemon lê
`~/.tico` para configuração, chaves e token de autenticação, e no Windows ele
precisa de uma sessão de desktop real para alcançar a GPU. Um serviço rodando
como root/SYSTEM não teria nenhum dos dois — por isso o início é no login.

| Plataforma | O que é escrito | Gerenciado por |
| --- | --- | --- |
| Linux | `~/.config/systemd/user/tico.service` | `systemctl --user` |
| macOS | `~/Library/LaunchAgents/dev.tico.daemon.plist` | `launchctl` |
| Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`Tico`) | Chave `Run` do usuário (`tico-daemon`, sem janela de console) |

No Linux, use `--linger` se quiser o daemon no ar antes de qualquer login, em
uma máquina sem monitor que você acessa pela rede:

```bash
tico service install --linger   # roda loginctl enable-linger
```

> [!TIP]
> **O custo disso é baixo.** O início automático sobe apenas o daemon FastAPI,
> que é um processo leve; o `llama-server` e os vários GB de pesos continuam
> sendo carregados sob demanda, na primeira requisição que de fato precise do
> modelo local.

> [!NOTE]
> No Windows, a chave `Run` não é bloqueada por política de grupo ou MDM (ao
> contrário do Agendador de Tarefas), e o `tico-daemon` roda no subsistema GUI
> para nenhuma janela de console piscar no login (os logs vão para
> `~/.tico/logs/daemon.log`). A contrapartida é que o Windows não reinicia o
> daemon automaticamente após uma queda. O `llama-server` fica associado a um
> Windows Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), então o kernel o
> encerra automaticamente se o daemon sair ou cair.

---

## Use como endpoint OpenAI

O daemon fala a API de chat-completions da OpenAI em
`http://127.0.0.1:8000/v1`, então SDKs existentes funcionam sem mudança:

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="not-needed")
resp = client.chat.completions.create(
    model="auto",                      # ou um id específico do catálogo
    messages=[{"role": "user", "content": "Por que quantização q4 economiza memória?"}],
)
print(resp.choices[0].message.content)
```

As respostas trazem os headers `X-Tico-Provider`, `X-Tico-Model`, `X-Tico-Mode`
e `X-Tico-Fallback`, além de um objeto `tico` no corpo JSON (ou no primeiro
chunk SSE em streaming) — você sempre sabe se a resposta veio da sua máquina ou
de uma camada gratuita de nuvem.

Os contratos completos de endpoints, parâmetros de RAG e códigos de erro estão
em [docs/referencia.md](docs/referencia.md).

---

## Modelo de segurança

> [!WARNING]
> O daemon lê arquivos locais, inicia subprocessos e guarda chaves de API.
> Leia esta seção e [SECURITY.md](SECURITY.md) antes de vinculá-lo a um
> endereço fora do loopback.

- **Loopback é a fronteira de confiança.** Em `127.0.0.1`, o daemon aceita
  requisições sem autenticação: quem chama já é usuário local. Em qualquer
  outro endereço, **o token Bearer é obrigatório** e não pode ser desligado —
  `--no-auth` fora de loopback é recusado.
- **Tokens.** Gerados no primeiro start exposto em `~/.tico/daemon_token`
  (modo `0600`), ou fornecidos via `TICO_AUTH_TOKEN`. Clientes enviam
  `Authorization: Bearer <token>`.
- **Downloads são verificados.** Arquivos GGUF são conferidos contra o SHA-256
  fixado no catálogo ou contra o digest que o HuggingFace anuncia; divergência
  descarta o arquivo. O pacote do `llama-server` não tem checksum publicado,
  então seu digest é registrado no primeiro download (`bin/manifest.json`) e
  uma mudança posterior é recusada em vez de executada. `--allow-unverified` é
  a saída explícita.
- **Arquivos compactados.** A extração rejeita travessia de caminho e usa o
  filtro `data` do tar, que bloqueia symlinks que escapam, device nodes e bits
  setuid.
- **Leitura de disco.** `POST /api/rag/ingest/path` é irrestrito em loopback.
  Num daemon exposto, fica desligado até você autorizar diretórios via
  `TICO_RAG_ROOTS`.
- **Segredos em repouso.** `~/.tico/` é `0700` e `config.json` é `0600` em
  POSIX. As chaves ficam em texto plano — trate o diretório de dados de acordo.

Encontrou uma vulnerabilidade? Veja [SECURITY.md](SECURITY.md).

---

## Configuração

As preferências ficam em `~/.tico/config.json` e podem ser sobrescritas
por variáveis de ambiente:

| Variável | Efeito |
| --- | --- |
| `TICO_DATA_DIR` | Move modelos, binários, banco e config para outro lugar |
| `TICO_AUTH_TOKEN` | Token Bearer do daemon (prevalece sobre `~/.tico/daemon_token`) |
| `TICO_RAG_ROOTS` | Raízes autorizadas de ingestão, separadas pelo separador do SO |
| `TICO_LLAMA_BIN` | Usa o seu próprio build do `llama-server` |
| `TICO_LANG` | Idioma da CLI: `en` ou `pt-BR` (padrão: locale do sistema) |
| `TICO_REASONING_EFFORT` | Esforço padrão de raciocínio: `none`, `low`, `medium` (padrão) ou `high` |
| `TICO_AUTO_COMPACT_CONTEXT` | Compacta automaticamente saídas antigas de ferramentas/turnos antes de estourar `ctx_size` (padrão: `true`) |
| `GROQ_API_KEY` | Contingência gratuita na nuvem (Groq) |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Contingência gratuita na nuvem (Google Gemini) |
| `OPENROUTER_API_KEY` | Contingência gratuita na nuvem (OpenRouter `:free`) |

### Estrutura interna

Tudo o que o Tico armazena fica em `~/.tico/` (ou em `TICO_DATA_DIR`):

```text
~/.tico/
├── config.json         # Modo de roteamento, preferências e chaves (0600 em POSIX)
├── daemon_token        # Token Bearer gerado para binds fora de loopback (0600)
├── tico.db             # Banco SQLite: conversas + índice RAG FTS5
├── chat_history        # Histórico do prompt no terminal
├── bin/
│   ├── llama-server    # Binário do runtime baixado
│   └── manifest.json   # Digest SHA-256 (TOFU) do pacote do runtime
├── models/             # Pesos GGUF baixados (rebaixáveis)
└── logs/
    └── daemon.log      # Log em modo anexação (stdout/stderr do daemon)
```

---

## Sessão de chat no terminal

`tico` (ou `tico chat`) abre uma TUI Textual em fluxo: a resposta não vem
dentro de uma caixa, mas marcada na margem (`▌`). O composer fica fixo no
rodapé e se apaga ao enviar, então o transcript guarda uma linha por turno:

```text
Tico v0.4.0 • /help para comandos

❯ o que é quantização q4?

▌ Quantização q4 guarda cada peso em cerca de 4 bits em vez de 16, o que reduz
  a memória para aproximadamente um quarto ao custo de um pouco de qualidade.

modo auto • ● qwen2.5-3b-q4 • ctx 12% • ○ RAG off
──────────────────────────────────────────────────────────────────────────────
❯
```

Enquanto a resposta não começa, o indicador nomeia a etapa em curso em vez de um
"processando" genérico — conectando, roteando, carregando o modelo. A linha de
telemetria (`TTFT`, `tok/s`) só aparece quando o turno fugiu do esperado:
fallback, provedor de nuvem, interrupção ou espera acima de 10 s. Para vê-la
sempre, use `tico -v chat`.

| Atalho | O que faz |
| --- | --- |
| `↑` / `↓` | Navega o histórico (persistido em `~/.tico/chat_history`) |
| `/` | Abre o menu de comandos com autocompletar |
| `@` | Completa caminhos de arquivo (útil com `/rag add`) |
| `\` no fim da linha | Continua a mensagem na linha seguinte |
| `Ctrl+M` | Abre o seletor de modelos |
| `Ctrl+B` | Alterna a barra lateral (hardware, RAG, conversas) |
| `Ctrl+N` | Inicia uma nova conversa |
| `Ctrl+L` | Limpa o transcript |
| `F1` | Abre a ajuda |
| `Esc` | Interrompe a geração ou fecha modais |
| `Ctrl+Q` / `Ctrl+D` | Encerra a sessão |

A status line mostra `ctx N%` — quanto da janela de contexto a conversa já
ocupa. Fica amarela a partir de 70% e vermelha a partir de 90%, antes de a
conversa começar a perder o próprio início. Use `/new` para recomeçar. Digite
`/help` para a lista completa de comandos.

---

## App desktop (desenvolvimento)

Um cliente Tauri v2 + React vive em `desktop/`. Ele resolve o daemon pelo shell
em Rust, confirma que quem responde na porta é realmente o Tico antes de
enviar qualquer coisa, e apresenta o token quando o daemon exige um.

```bash
cd desktop
npm install
npm run tauri dev
```

Pré-requisitos: Node.js 20+, Rust, um toolchain C e um runtime de webview. Veja
[CONTRIBUTING.md](CONTRIBUTING.md#desktop-app) — a escolha do toolchain Rust no
Windows não é óbvia.

---

## Tico, o mascote

<img src="mascot/assets/tico.png" width="320" alt="Tico, o mascote do Tico">

**Tico** é um núcleo de IA do tamanho de um tico: pensa no seu próprio PC e só
chama a nuvem quando precisa. Ele é um seixo de bolso desenhado em Block
Elements (`U+2580–U+259F`), então aparece igual no terminal e nos assets:

```text
 ▄▄▄     ▄▄▄     ▄▄▄
██ ██   ██▄██   █   █
 ▀▀▀     ▀▀▀     ▀▀▀
parado  pensando  pronto
```

Ele aparece em `tico version`, com espaço em volta. No cabeçalho do chat não:
três linhas de blocos espremidas ao lado de texto se fundem num borrão na
fonte do terminal, e um borrão cumprimenta pior que nada.

O cabeçalho do chat leva o **wordmark**, quatro linhas de traços de duas
colunas ao lado de três linhas de fatos. A lição por trás de remover o mascote
era sobre largura de traço, não sobre ter marca: traço de uma coluna é
justamente o que funde, e duas colunas continuam separáveis em qualquer
tamanho de fonte sensato. Terminal estreito continua recebendo a linha única.

---

## Desenvolvimento

```bash
pytest                            # suíte de testes Python
ruff check tico_llm tests scripts # lint
python scripts/check_version_sync.py

cd desktop && npm run typecheck && npm run lint && npm test && npm run build
cd desktop/src-tauri && cargo test --lib
```

Contribuições são bem-vindas — comece por [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

[MIT](LICENSE) © João Pedro
