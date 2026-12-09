# Guia do Tico

Este guia é para quem quer **usar** o Tico. Ele não supõe que você saiba o que
é um GGUF, quantização ou VRAM — onde esses termos aparecerem, eles vêm
explicados. Se você procura como o Tico funciona por dentro, veja
[arquitetura.md](arquitetura.md).

*[Read in English](user-guide.md)*

---

## O que o Tico faz

O Tico roda um modelo de linguagem — o tipo de programa por trás do ChatGPT —
**no seu computador**, sem enviar o que você escreve para lugar nenhum.

Isso costuma exigir uma máquina cara. O Tico parte do oposto: ele mede quanta
memória a sua máquina tem livre de verdade e escolhe o maior modelo que cabe
**com o sistema ainda respirando**. Se nenhum couber, ele diz isso em vez de
travar o computador.

Quando você permite, ele também sabe usar camadas gratuitas de serviços na
nuvem — mas só quando você permite, e você vê qual foi usado em cada resposta.

---

## Instalação

O Tico é um programa de linha de comando com um aplicativo de desktop
opcional. Instale o programa primeiro: **o aplicativo é uma casca em volta
dele** e não funciona sozinho.

```bash
uv tool install tico-llm     # ou: pipx install tico-llm
tico setup
```

`tico setup` baixa duas coisas: o motor que executa o modelo e o modelo em si.
São alguns gigabytes, uma vez só. Ele pergunta, ao final, se o Tico deve subir
sozinho quando você liga o computador — responder "não" não limita nada, só
significa que você abre o Tico quando quiser.

Para o aplicativo de desktop, baixe o instalador da
[página de releases](https://github.com/masteryogo/tico-llm/releases) e abra-o
depois do `tico setup`.

> **Os instaladores não são assinados digitalmente.** O Windows vai mostrar um
> aviso do SmartScreen ("Mais informações" → "Executar assim mesmo") e o macOS
> vai recusar a primeira abertura (clique com o botão direito → Abrir).
> Assinatura custa uma licença anual por sistema; o projeto ainda não a tem.
> Isso é um fato sobre o orçamento, não sobre o conteúdo do arquivo.

---

## Primeiro contato: `tico doctor`

Antes de qualquer coisa, vale rodar:

```bash
tico doctor
```

Ele responde três perguntas sobre a **sua** máquina. Numa máquina real a saída
se parece com isto:

```
=== Hardware e runtime ===
Sistema: Windows (AMD64)
CPU: AMD Ryzen 7 7435HS (8C/16T, AVX2=sim, AVX512=não)
RAM: 18.16 GB livre / 31.74 GB total (orçamento anti-swap: 15.44 GB)
GPU: NVIDIA GeForce RTX 3050 Laptop GPU (4.0 GB cuda)
Backend / classe: cuda / high
llama-server: ⚠ Não instalado (rode `tico setup`)

=== Recomendação Anti-Swap ===
Modelo: qwen2.5-7b-q4 (Qwen 2.5 7B Instruct (Q4_K_M))
Contexto / KV: 16384 tokens • KV q8_0/q8_0 (~0.47 GB)
Execução: 14 camadas GPU • 6 threads CPU
Memória est.: 5.65 GB total (RAM ~2.50 GB, VRAM ~3.15 GB)
Status GGUF: ⚠ Pendente (`tico setup qwen2.5-7b-q4`)

=== Roteador Híbrido ===
Modo padrão: auto
Cloud Free: ○ Groq  ○ Gemini  ○ OpenRouter
```

Lendo de cima para baixo:

- **"orçamento anti-swap"** é o limite que o Tico se impõe. *Swap* é quando o
  computador fica sem memória e começa a usar o disco como se fosse memória —
  o momento em que tudo fica lento e o cursor engasga. O Tico reserva uma
  folga para o sistema e nunca escolhe um modelo que ultrapasse o que sobra.
- **"Recomendação Anti-Swap"** é o maior modelo que cabe nessa conta. Se a
  resposta fosse "nenhum", ele diria — não tentaria mesmo assim.
- **Cloud Free** mostra quais serviços gratuitos você configurou. `○` é não
  configurado, e isso não impede nada: só limita o Tico ao seu computador.

---

## Conversando

```bash
tico
```

Só isso. Sem argumento nenhum, `tico` abre a conversa — e sobe o motor por
baixo se ele estiver parado.

Se preferir uma pergunta só, direto:

```bash
tico chat "explique recursão para uma criança"
```

E em scripts, lendo da entrada padrão:

```bash
cat erro.log | tico chat "o que causou este erro?"
```

### Quando a resposta não vem do seu computador

O Tico tem três modos, e você escolhe:

| modo | o que faz |
|---|---|
| `local` | **Nunca** sai da máquina. Nenhum texto seu é enviado a lugar nenhum. |
| `cloud_free` | Usa as camadas gratuitas que você configurou. |
| `auto` | Tenta o seu computador primeiro; recorre à nuvem gratuita quando o pedido não cabe localmente. |

Para fixar um modo:

```bash
tico mode local
```

Ou só para a conversa atual:

```bash
tico chat --mode local "..."
```

Cada resposta diz de onde veio. Se você está em `auto` e quer certeza de que
nada saiu da máquina, use `local` — a garantia vem do modo, não da sorte.

Para habilitar a nuvem gratuita você precisa de chaves, que são gratuitas nos
três serviços:

```bash
tico keys --groq SUA_CHAVE
```

Elas ficam em `~/.tico/config.json`, no seu computador.

---

## O aplicativo de desktop

Tudo o que este guia mostra em comandos também se faz pelo aplicativo, menos a
instalação. Se você não usa terminal, esta seção é a sua.

O aplicativo **não funciona sozinho**: ele conversa com o mesmo programa que o
`tico setup` instalou. Se ele reclamar que o serviço não respondeu, o problema
está no programa, não nele.

### A barra de cima

Da esquerda para a direita:

- **A marca e o nome.** Só identificação.
- **O modelo ativo** — um botão que abre a lista de modelos. Cada linha diz se
  o modelo já está em disco ou quanto ele precisaria baixar.
- **O modo** — o mesmo `local` / `auto` / `cloud_free` da linha de comando.
  Clique para trocar. É o controle mais importante da tela: ele decide se o
  que você escreve pode sair da máquina.
- **A memória**, por exemplo `2.5 / 13.2 GB`. O primeiro número é o que o
  modelo carregado está ocupando; o segundo é o teto que o Tico se impôs para
  não deixar a máquina paginar. Enquanto o primeiro for menor, está tudo bem.
- **Consultar documentos** — a chave que faz as respostas usarem os seus
  arquivos indexados. O número ao lado é quantos estão disponíveis.

### A barra lateral

- **Histórico** — suas conversas, com **Nova conversa** no topo. Elas ficam no
  seu computador, em `~/.tico/tico.db`.
- **Arquivos locais** — os documentos indexados, com **Gerenciar** para
  adicionar ou remover. É o equivalente ao `tico rag add`.
- No rodapé, **Modelos em disco** (com quanto espaço ocupam) e
  **Configurações**.

O botão no canto superior recolhe a barra quando você quiser a conversa
inteira na tela.

### Modelos em disco

Abre a tela de modelos, que é onde mora o detalhe pesado: o **medidor de
memória anti-swap**, com o teto da máquina, quanto está ativo e quanto um
download em curso vai somar. É daqui que você baixa um modelo novo ou troca o
que está carregado.

O medidor fica aqui, e não na conversa, de propósito: é um número que você
consulta quando vai decidir algo, não enquanto conversa.

### Configurações

Abre como janela sobre a conversa, com três grupos:

- **Aparência** — tema (claro ou escuro) e idioma. O idioma muda o aplicativo
  inteiro na hora.
- **Provedores** — as chaves das camadas gratuitas de nuvem, as mesmas do
  `tico keys`. O `0/3` ao lado de "Configurações" na barra lateral conta
  quantas das três você já preencheu.

Fecha com `Esc`, clicando fora, ou no `X`.

### Atalhos e acessibilidade

A janela de configurações prende o `Tab` dentro dela enquanto está aberta, e
devolve o foco ao botão que a abriu quando fecha — você não é jogado de volta
ao topo da página.


## Seus documentos

O Tico pode responder a partir de arquivos seus, sem enviá-los para lugar
nenhum. Isso costuma ser chamado de RAG; na prática é uma busca no seu
próprio índice antes de responder.

```bash
tico rag add ~/Documentos/contratos     # indexa um arquivo ou uma pasta
tico rag list                           # o que está indexado
tico rag search "rescisão"              # confere o que ele encontra
tico chat --rag "o que o contrato diz sobre rescisão?"
```

As respostas citam os trechos usados, para você poder conferir em vez de
acreditar.

---

## Onde ficam as suas coisas

Tudo numa pasta só, `~/.tico`:

| o que | onde | se apagar |
|---|---|---|
| modelos baixados | `~/.tico/models` | rebaixáveis com `tico setup` |
| motor (`llama-server`) | `~/.tico/bin` | rebaixável com `tico setup` |
| **conversas e índice** | `~/.tico/tico.db` | **não volta** |
| chaves e preferências | `~/.tico/config.json` | refazível à mão |
| registros de erro | `~/.tico/logs` | descartável |

A distinção importa quando você for liberar espaço: `models` e `bin` ocupam
gigabytes e voltam com um comando; `tico.db` ocupa kilobytes e não volta.

---

## Iniciar junto com o computador

```bash
tico service install     # registra
tico service status      # confere
tico service uninstall   # remove
```

No Windows isso usa a chave `Run` do seu próprio usuário — a mesma que o
Docker Desktop, o Steam e o Chrome usam. Ela não reinicia o Tico se ele
quebrar; o agendador de tarefas faria isso, mas pode ser bloqueado por
política da empresa, e um recurso que às vezes não pode ser registrado é pior
que um que sempre pode.

**Desinstale o início automático antes de desinstalar o Tico.** Na outra
ordem, sobra uma entrada apontando para um programa que não existe mais, e o
Windows tenta executá-la a cada login, em silêncio.

---

## Quando algo dá errado

**"llama-server: ⚠ Não instalado"** — falta rodar `tico setup`.

**O computador ficou lento durante uma resposta.** Rode `tico doctor` e
compare a memória livre com o orçamento. Se a máquina ficou com menos memória
disponível desde o `setup` (outro programa pesado aberto, por exemplo), o
modelo escolhido na época pode não caber mais. `tico catalog` mostra quais
cabem agora.

**Nenhum modelo cabe.** É uma resposta legítima, não uma falha: o Tico se
recusa a lançar algo que vai paginar para o disco. Use `cloud_free` ou libere
memória.

**O aplicativo de desktop não acha o daemon.** Ele fala com
`http://127.0.0.1:8000`. Confira com `tico service status`, ou suba na mão com
`tico serve`.

**Registros de erro** ficam em `~/.tico/logs/daemon.log`. Eles são anexados,
nunca sobrescritos, então o erro de ontem continua lá depois de um reinício.

---

## Desinstalar

```bash
tico service uninstall          # primeiro, sempre
uv tool uninstall tico-llm      # ou: pipx uninstall tico-llm
```

Isso remove o programa, mas **não** a pasta `~/.tico`. Para apagar também os
modelos e as conversas:

```bash
rm -rf ~/.tico                  # Windows: rmdir /s "%USERPROFILE%\.tico"
```

Se quiser guardar as conversas antes, copie `~/.tico/tico.db` — é um banco
SQLite comum e abre em qualquer leitor.

### O aplicativo de desktop sai separado

O aplicativo é instalado pelo sistema, não pelo `uv` ou `pipx`, então
desinstalar o programa **não** o remove. No Windows ele vive em
`C:\Program Files\Tico` e sai por *Configurações → Aplicativos → Tico →
Desinstalar*. No macOS, arraste `Tico.app` para o Lixo. No Linux, use o
gerenciador de pacotes que instalou o `.deb` ou o `.rpm` (um AppImage é só um
arquivo: apague-o).

Removê-lo não apaga nada seu: suas conversas e documentos estão em `~/.tico`,
não dentro do aplicativo.
