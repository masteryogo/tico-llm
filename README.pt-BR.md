# Tico

**Rode um LLM de verdade no computador que você já tem.** O Tico
dimensiona o modelo pela RAM livre para nunca cair em swap, serve tudo atrás de
uma API compatível com a OpenAI, e só recorre às camadas gratuitas de nuvem se
você deixar.

*[Read in English](README.md)*

[![CI](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml/badge.svg)](https://github.com/masteryogo/tico-llm/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

## Documentação

- **[Guia do usuário](docs/guia-do-usuario.md)** - instalação, os três modos,
  seus próprios documentos, onde ficam seus arquivos e o que fazer quando algo
  quebra. Escrito para quem não sabe de antemão o que é um GGUF.
- **[Arquitetura](docs/architecture.md)** - o formato do sistema, a superfície
  HTTP e as razões por trás das decisões que parecem estranhas de fora.

---

## Por que ele existe

Quase todo guia de "rodar LLM local" pressupõe uma workstation. O Tico
pressupõe o contrário: um notebook com 4–8 GB de RAM utilizável, sem Docker,
sem CUDA Toolkit e com orçamento zero. Ele mede o que a máquina realmente tem e
escolhe o maior modelo que cabe **com o sistema operacional ainda respirando**.

- **Sem swap, por construção.** Lê RAM total/disponível, recursos de CPU
  (AVX2/AVX-512) e VRAM da GPU, trava o `ctx_size` e quantiza o KV cache
  (`Q8_0`/`Q4_0` com Flash Attention) para o modelo caber num orçamento seguro.
  Um modelo que pagina para disco é reportado, não executado.
- **Sem Docker, sem toolchain.** Baixa um binário `llama-server` pré-compilado
  para a sua plataforma e backend (CPU / Vulkan / CUDA / Metal), mais os pesos
  GGUF. Builds CUDA já trazem o cuDART correspondente, dispensando o Toolkit.
- **Sua máquina primeiro, nuvem só se você pedir.** `local` nunca sai do
  dispositivo. `auto` e `cloud_free` tentam as camadas gratuitas (Groq → Gemini
  → OpenRouter `:free`) e voltam ao local em `429`. Toda resposta diz qual motor
  respondeu.
- **RAG sem PyTorch.** SQLite FTS5 com BM25 (com suporte a acentuação), mais
  embeddings opcionais servidos pelo próprio `llama-server`.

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

### App desktop

Os instaladores para Linux, macOS e Windows são anexados a cada
[release](https://github.com/masteryogo/tico-llm/releases). O app é uma casca
em volta do daemon e **não** embute Python, então instale o CLI acima e rode
`tico setup` antes. Os instaladores não são assinados, então o SmartScreen do
Windows e o Gatekeeper do macOS vão avisar na primeira execução.

### A partir do código-fonte

```bash
git clone https://github.com/masteryogo/tico-llm.git
cd tico-llm
uv venv && uv pip install -e ".[docs,dev]"
```

## Começo rápido

```bash
tico doctor     # o que esta máquina aguenta, e por quê
tico setup      # baixa o llama-server + o GGUF recomendado
tico chat       # comece a conversar (ele sobe o daemon sozinho)
```

É esse o caminho feliz inteiro. O `chat` inicia o daemon automaticamente, então
você não precisa de um segundo terminal.

### Os demais comandos

| Comando | O que faz |
| --- | --- |
| `tico doctor` | Relatório de hardware, modelo recomendado, status dos provedores |
| `tico catalog` | Todos os modelos curados e quais cabem sem swap |
| `tico setup [modelo]` | Baixa o binário do runtime e os pesos |
| `tico pull <modelo>` | Baixa um modelo específico (com retomada) |
| `tico mode <auto\|local\|cloud_free>` | Define o modo de roteamento padrão |
| `tico keys --groq ... --gemini ... --openrouter ...` | Salva chaves gratuitas |
| `tico serve` | Sobe o daemon compatível com OpenAI |
| `tico chat [prompt]` | TUI interativa, ou uma resposta única |
| `tico service install` | Sobe o daemon a cada login |
| `tico rag add <caminho>` | Indexa arquivos no RAG local |
| `tico rag list` / `rag search <consulta>` | Inspeciona e consulta o índice |

## Início automático

O `tico setup` oferece o registro do início automático no final, então você
roda o setup uma vez só e o Tico passa a estar sempre disponível. Dá para fazer
depois também:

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
| Windows | uma tarefa chamada `Tico Daemon` | Agendador de Tarefas |

No Linux, use `--linger` se quiser o daemon no ar antes de qualquer login, em
uma máquina sem monitor que você acessa pela rede:

```bash
tico service install --linger   # roda loginctl enable-linger
```

**O custo disso é baixo.** O início automático sobe o daemon FastAPI, que é um
processo pequeno; o `llama-server` e os vários GB de pesos continuam sendo
carregados sob demanda, na primeira requisição que de fato precise do modelo
local.

Uma ressalva no Windows: o Agendador encerra a tarefa com `TerminateProcess`,
que não entrega sinal algum capturável pelo Python, então o daemon não executa
seu caminho de encerramento e o `llama-server` pode ficar para trás. O Tico
detecta e limpa esse resíduo no próximo início, usando o PID registrado mais
uma verificação de que o processo é mesmo um `llama-server` dentro do seu
diretório de dados.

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

As respostas trazem os headers `X-Tico-Provider`, `-Model`, `-Mode` e
`-Fallback`, além de um objeto `tico` no corpo JSON — você sempre sabe se
a resposta veio da sua GPU ou de uma camada gratuita de nuvem.

## Modelo de segurança

O daemon lê arquivos locais, inicia processos e guarda chaves de API. Leia isto
antes de expô-lo.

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
  então seu digest é registrado no primeiro download e uma mudança posterior é
  recusada em vez de executada. `--allow-unverified` é a saída explícita.
- **Arquivos compactados.** A extração rejeita travessia de caminho e usa o
  filtro `data` do tar, que bloqueia symlinks que escapam, device nodes e bits
  setuid.
- **Leitura de disco.** `POST /api/rag/ingest/path` é irrestrito em loopback.
  Num daemon exposto, fica desligado até você autorizar diretórios via
  `TICO_RAG_ROOTS`.
- **Segredos em repouso.** `~/.tico/` é `0700` e `config.json` é `0600` em
  POSIX. As chaves ficam em texto plano — trate o diretório de dados de acordo.

Encontrou uma vulnerabilidade? Veja [SECURITY.md](SECURITY.md).

## Configuração

As preferências ficam em `~/.tico/config.json` e podem ser sobrescritas
por variáveis de ambiente.

| Variável | Efeito |
| --- | --- |
| `TICO_DATA_DIR` | Move modelos, binários, banco e config para outro lugar |
| `TICO_AUTH_TOKEN` | Token Bearer do daemon (prevalece sobre o arquivo) |
| `TICO_RAG_ROOTS` | Raízes autorizadas de ingestão, separadas pelo separador do SO |
| `TICO_LLAMA_BIN` | Usa o seu próprio build do `llama-server` |
| `TICO_LANG` | Idioma da CLI: `en` ou `pt-BR` (padrão: locale do sistema) |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Contingência na nuvem |

## Sessão de chat no terminal

A sessão interativa usa uma TUI em fluxo: a resposta não vem dentro de uma
caixa, mas marcada na margem (`▌`). O cabeçalho é uma linha. O composer fica
fixo no rodapé e se apaga ao enviar, então o transcript guarda uma linha por
turno:

```
Tico v0.2.0 • /help para comandos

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
| `Ctrl+C` | Interrompe a geração em andamento, sem encerrar a sessão |
| `Ctrl+D` ou `/sair` | Encerra a sessão |

A status line mostra `ctx N%` — quanto da janela de contexto a conversa já
ocupa. Fica amarela a partir de 70% e vermelha a partir de 90%, antes de a
conversa começar a perder o próprio início. Use `/new` para recomeçar. Digite
`/help` para a lista completa de comandos.

> **Nota:** a superfície de comandos (`--help`, erros, tabelas) está traduzida;
> as strings da sessão interativa ainda são só em português. Veja
> [CONTRIBUTING.md](CONTRIBUTING.md#translating-the-interactive-session).

## App Desktop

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

## Tico, o mascote

<img src="mascot/assets/tico.png" width="320" alt="Tico, o mascote do Tico">

**Tico** é um núcleo de IA do tamanho de um tico: pensa no seu próprio PC e só
chama a nuvem quando precisa. Ele é um seixo de bolso desenhado em Block
Elements (`U+2580–U+259F`), então aparece igual no terminal e nos assets:

```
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

## Desenvolvimento

```bash
pytest                            # suíte de testes Python
ruff check tico_llm tests        # lint
python scripts/check_version_sync.py

cd desktop && npm run typecheck && npm run lint && npm run build
cd desktop/src-tauri && cargo test --lib
```

Contribuições são bem-vindas — comece por [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

[MIT](LICENSE) © João Pedro
