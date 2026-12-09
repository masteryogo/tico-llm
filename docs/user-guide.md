# Tico user guide

This guide is for people who want to **use** Tico. It does not assume you know
what a GGUF, quantization or VRAM is — where those words appear, they come
explained. If you are after how Tico works inside, see
[architecture.md](architecture.md).

*[Leia em português](guia-do-usuario.md)*

---

## What Tico does

Tico runs a language model — the kind of program behind ChatGPT — **on your
own computer**, without sending what you write anywhere.

That usually demands an expensive machine. Tico starts from the opposite
assumption: it measures how much memory your machine actually has free and
picks the largest model that fits **with the operating system still
breathing**. If none fits, it says so instead of freezing your computer.

When you allow it, it can also use free cloud tiers — but only when you allow
it, and every answer tells you which one served it.

---

## Installing

Tico is a command-line program with an optional desktop app. Install the
program first: **the app is a shell around it** and does nothing on its own.

```bash
uv tool install tico-llm     # or: pipx install tico-llm
tico setup
```

`tico setup` downloads two things: the engine that runs the model, and the
model itself. That is a few gigabytes, once. At the end it asks whether Tico
should start by itself when you turn the computer on — answering "no" limits
nothing, it just means you open Tico when you want it.

For the desktop app, download an installer from the
[releases page](https://github.com/masteryogo/tico-llm/releases) and open it
after `tico setup`.

> **The installers are not code-signed.** Windows SmartScreen will warn you
> ("More info" → "Run anyway") and macOS Gatekeeper will refuse the first
> launch (right-click → Open). Signing costs a yearly licence per platform,
> and the project does not have one yet. That is a fact about the budget, not
> about what is in the file.

---

## First contact: `tico doctor`

Before anything else, this is worth running:

```bash
tico doctor
```

It answers three questions about **your** machine. On a real one the output
looks like this:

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

(Tico speaks your system's language; set `TICO_LANG=en` for English.)

Reading top to bottom:

- **The anti-swap budget** is the ceiling Tico imposes on itself. *Swapping*
  is what happens when a computer runs out of memory and starts using the disk
  as if it were memory — the moment everything crawls and the cursor stutters.
  Tico reserves headroom for the system and never picks a model that exceeds
  what is left.
- **The recommendation** is the largest model that fits inside that sum. If
  the answer were "none", it would say so rather than try anyway.
- **Cloud Free** shows which free services you have configured. `○` means not
  configured, and that blocks nothing: it only keeps Tico on your machine.

---

## Talking to it

```bash
tico
```

That is all. With no arguments, `tico` opens the conversation — and starts the
engine underneath if it is not running.

For a single question:

```bash
tico chat "explain recursion to a child"
```

And in scripts, reading standard input:

```bash
cat error.log | tico chat "what caused this error?"
```

### When an answer does not come from your computer

Tico has three modes, and you choose:

| mode | what it does |
|---|---|
| `local` | **Never** leaves the machine. None of your text is sent anywhere. |
| `cloud_free` | Uses the free tiers you have configured. |
| `auto` | Tries your computer first; falls back to the free cloud when a request does not fit locally. |

To set a default:

```bash
tico mode local
```

Or just for one conversation:

```bash
tico chat --mode local "..."
```

Every answer states where it came from. If you are on `auto` and want
certainty that nothing left the machine, use `local` — the guarantee comes
from the mode, not from luck.

Enabling the free cloud needs keys, which are free at all three services:

```bash
tico keys --groq YOUR_KEY
```

They are stored in `~/.tico/config.json`, on your computer.

---

## The desktop app

Everything this guide shows as a command can also be done in the app, except
installing. If you do not use a terminal, this section is yours.

The app **does not work on its own**: it talks to the same program `tico
setup` installed. If it complains that the service did not answer, the problem
is in that program, not in the app.

### The top bar

Left to right:

- **The mark and the name.** Identification only.
- **The active model** — a button that opens the model list. Each row says
  whether the model is already on disk, or how much it would have to download.
- **The mode** — the same `local` / `auto` / `cloud_free` as the command line.
  Click to change it. It is the most important control on the screen: it
  decides whether what you write may leave the machine.
- **Memory**, for example `2.5 / 13.2 GB`. The first number is what the loaded
  model is taking; the second is the ceiling Tico imposed on itself to keep
  the machine from paging. While the first stays below it, you are fine.
- **Search documents** — the switch that makes answers use your indexed files.
  The number beside it is how many are available.

### The sidebar

- **History** — your conversations, with **New chat** at the top. They stay on
  your computer, in `~/.tico/tico.db`.
- **Local files** — the indexed documents, with **Manage** to add or remove.
  This is the equivalent of `tico rag add`.
- At the bottom, **Models on disk** (with how much space they take) and
  **Settings**.

The button in the top corner collapses the sidebar when you want the whole
screen for the conversation.

### Models on disk

Opens the models screen, which is where the heavy detail lives: the
**anti-swap memory meter**, with the machine's ceiling, how much is active and
how much a running download will add. This is where you fetch a new model or
switch the loaded one.

The meter is here and not in the conversation on purpose: it is a number you
consult when deciding something, not while talking.

### Settings

Opens as a window over the conversation, with three groups:

- **Appearance** — theme (light or dark) and language. The language changes
  the whole app immediately.
- **Providers** — the keys for the free cloud tiers, the same ones `tico keys`
  sets. The `0/3` beside "Settings" in the sidebar counts how many of the
  three you have filled in.

Close it with `Esc`, by clicking outside, or on the `X`.

### Keyboard and accessibility

The settings window keeps `Tab` inside it while open, and returns focus to the
button that opened it when it closes — you are not thrown back to the top of
the page.


## Your documents

Tico can answer from your own files without sending them anywhere. This is
usually called RAG; in practice it is a search over your own index before
answering.

```bash
tico rag add ~/Documents/contracts    # index a file or a folder
tico rag list                         # what is indexed
tico rag search "termination"         # check what it finds
tico chat --rag "what does the contract say about termination?"
```

Answers cite the passages they used, so you can check rather than trust.

---

## Where your things live

All in one folder, `~/.tico`:

| what | where | if deleted |
|---|---|---|
| downloaded models | `~/.tico/models` | re-downloadable with `tico setup` |
| engine (`llama-server`) | `~/.tico/bin` | re-downloadable with `tico setup` |
| **conversations and index** | `~/.tico/tico.db` | **does not come back** |
| keys and preferences | `~/.tico/config.json` | redoable by hand |
| error logs | `~/.tico/logs` | disposable |

The distinction matters when you free up space: `models` and `bin` take
gigabytes and come back with one command; `tico.db` takes kilobytes and does
not come back.

---

## Starting with the computer

```bash
tico service install     # register
tico service status      # check
tico service uninstall   # remove
```

On Windows this uses your own user's `Run` key — the same one Docker Desktop,
Steam and Chrome use. It does not restart Tico if it crashes; the Task
Scheduler would, but it can be blocked by company policy, and a feature that
sometimes cannot be registered is worse than one that always can.

**Uninstall autostart before uninstalling Tico.** The other way round leaves
an entry pointing at a program that no longer exists, and Windows tries to run
it at every sign-in, silently.

---

## When something goes wrong

**"llama-server: not installed"** — `tico setup` has not been run.

**The computer crawled during an answer.** Run `tico doctor` and compare free
memory against the budget. If the machine has less memory available than it
did at `setup` time (another heavy program open, say), the model chosen back
then may no longer fit. `tico catalog` shows which ones fit now.

**No model fits.** That is a legitimate answer, not a failure: Tico refuses to
launch something that will page to disk. Use `cloud_free` or free up memory.

**The desktop app cannot find the daemon.** It talks to
`http://127.0.0.1:8000`. Check with `tico service status`, or start it by hand
with `tico serve`.

**Error logs** are in `~/.tico/logs/daemon.log`. They are appended, never
overwritten, so yesterday's crash is still there after a restart.

---

## Uninstalling

```bash
tico service uninstall          # first, always
uv tool uninstall tico-llm      # or: pipx uninstall tico-llm
```

That removes the program but **not** the `~/.tico` folder. To delete the
models and conversations too:

```bash
rm -rf ~/.tico                  # Windows: rmdir /s "%USERPROFILE%\.tico"
```

To keep the conversations first, copy `~/.tico/tico.db` — it is an ordinary
SQLite database and opens in any reader.

### The desktop app goes separately

The app is installed by the operating system, not by `uv` or `pipx`, so
uninstalling the program does **not** remove it. On Windows it lives in
`C:\Program Files\Tico` and leaves through *Settings → Apps → Tico →
Uninstall*. On macOS, drag `Tico.app` to the Trash. On Linux, use whichever
package manager installed the `.deb` or `.rpm` (an AppImage is just a file:
delete it).

Removing it deletes nothing of yours: your conversations and documents are in
`~/.tico`, not inside the app.
