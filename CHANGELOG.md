# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Add documentation sets from the Documents tab.** The DevDocs catalogue -
  863 sets, from Python and MDN to PostgreSQL - is now browsable in the app:
  search it, see each set's download size, and index one with a button. Fetching
  the catalogue is **the only thing in Tico that needs the internet**, and it
  says so: offline it reports that plainly and everything already indexed keeps
  working, because the search itself runs on the local BM25 index. Indexing runs
  as a background job with download and page progress, can be cancelled, and a
  set can be removed again, which deletes exactly what it added. New endpoints:
  `GET /api/devdocs/catalog`, `GET /api/devdocs/installed`, `GET /api/devdocs/job`,
  `POST /api/devdocs/index`, `POST /api/devdocs/cancel`, `DELETE /api/devdocs/{slug}`.
  On the CLI, `tico-llm tools index-docs --slug rust` no longer needs a file path.

### Changed

- **The top bar is down to one question: which model answers.** Routing mode,
  the memory reading and the document switch moved into Settings, under a new
  **Answers** group that holds the two choices which change what comes back -
  where the answer is computed, and whether your own documents are read first.
  The three modes are now laid out side by side instead of hiding behind a
  badge that opened a menu, and the memory chip sits with the engines it
  measures. The bar was charging every conversation permanent width for
  settings chosen once and then left alone for weeks.

### Fixed

- **A daemon older than the app is no longer reported as "offline".** The
  desktop app and the daemon update separately, so a running daemon can answer
  `404` on a route the app relies on. `DaemonError` now carries the HTTP status,
  and the DevDocs panel tells the two apart: it asks the user to restart Tico
  instead of sending them to debug a working network.

- **The document table lists your own files again.** One DevDocs set is over a
  thousand documents, which buried a handful of personal notes under a scroll of
  rows. Docset pages are now summarised in a line under the table and managed as
  sets in the panel above; the indexed list there is collapsed by default.

- **Deleting a conversation asks first.** The trash icon in the history rail
  used to delete on the click, with no undo and no server-side copy. It now
  opens a confirmation naming the conversation and counting the messages about
  to be lost; focus lands on Cancel, and Esc dismisses it.

- **Stop a running answer.** While the desktop app streams a reply, the send
  button becomes a stop button (Esc in the composer does the same). It aborts
  the request, so the daemon sees the closed body and runs its stream cleanup —
  cancelling the tool loop and denying any pending approval. Whatever text had
  already arrived stays on screen; it is not persisted, because the daemon only
  records an answer it finished.

- **Tool use: Tico can be an MCP host.** With `tools_enabled` set, the local
  model can call tools — native ones (`rag_search` over your documents,
  `search_docs` over offline DevDocs) and any [MCP](https://modelcontextprotocol.io)
  server you configure in `mcp_servers` (Filesystem, Git, Fetch, SQLite,
  Desktop Commander, …). Tico runs the agentic loop server-side: it advertises
  the tools, executes the calls under policy, and loops until the model answers.
  Send `use_tools: true` to `POST /v1/chat/completions`; add `stream: true` to
  get one SSE `tico_tool_step` event per call. The MCP SDK ships in the optional
  `tools` extra: `pip install 'tico-llm[tools]'`.

- **A permission engine gates every tool call.** Reads run freely; writes and
  exec need confirmation. Where a human is present (`interactive: true` on a
  stream) an approval event is emitted and the loop waits for
  `POST /v1/tool_approvals/{id}`; on a headless caller the call is denied unless
  the operator pre-authorised the tool in `tool_overrides`. `tool_fs_roots`
  confines file tools, and every decision is written to `tool_audit.log`. The
  engine decides from the tool name and arguments, never the model's intent, so
  a prompt-injected document cannot talk its way past it.

- **Native file tools, no toolchain required.** When `tool_fs_roots` is set, the
  `tico` provider also offers `read_file`, `list_directory` and `find_file`,
  in-process and confined to those roots — so the model can read project files
  without Node, a `npx` server, or any MCP. `find_file` locates a file by name so
  the model can hand an exact path to `read_file` instead of spelling out a long
  path (which small models often garble). With no roots they are absent (no
  filesystem access at all), keeping the safe default. Large files are truncated
  before reaching the model's context.
- **The answer keeps the user's language.** A tool result is often English (a
  LICENSE, a stack trace, a config file), and small models would drift into
  English with it. The app and the TUI now declare their locale in the request
  (`language: "pt-BR"`), which becomes an explicit directive in the prompt, so a
  question asked in Portuguese is answered in Portuguese.

- **`tico tools` CLI.** `tico tools list` shows the tools the model can call and
  their read/write/exec class; `tico tools index-docs <db.json> --slug <name>`
  indexes a DevDocs set into the offline docs search.

## [0.4.0] - 2026-12-10

### Added

- **Models can be deleted from the disk.** `DELETE /api/local/models/{id}`
  removes the weights and any interrupted download, and says how many bytes it
  freed. `/api/catalog` now reports `disk_bytes` per model, counting the
  `.part` of a cancelled download: it can be several gigabytes and appeared
  nowhere else, so leaving it out would under-report exactly the space someone
  is trying to get back.

  The route refuses with `409 model_in_use` while the model is loaded,
  downloading, or (for the embedding model) held open by the embedding server.
  Windows will not delete a file another process has open, and a half-fetched
  `.part` is still being appended to; refusing first gives a sentence instead of
  a system error code.

  In the desktop catalogue, an installed model shows its size and a Delete
  button. The first click only arms it; the second names how much it frees.

- **Clicking a cloud engine in Settings takes you to its key field.** Rows for
  Groq, Google Gemini and OpenRouter are now actionable, with keyboard support.
  The form already sits below the table in the same dialog, so the click scrolls
  to and focuses the field instead of stacking a second window over it.

### Changed

- **The local engine is called "Tico"** in the desktop (answer badge and engine
  table) and in the terminal chat header, instead of "Motor local" / "local".
  The wire name stays `local`; only what the person sees changed.

## [0.3.3] - 2026-12-10

### Fixed

- **The app icon still said POCKETLLM.** The Dock, the taskbar, the installer
  and the release page were all advertising a product that no longer exists.
  The name went first; the second problem was scale, and that one is
  measurable. The mark took 34% of the side and 10% of the area, with 33% of
  empty margin above it alone - on a 32px icon that leaves 11 pixels of mark.
  It was a poster, not an icon: text and tagline are illegible at any real
  size, because 512px is the source file and not what anyone sees. Without the
  text the same mark grows to 72% of the side at 512 and 128px, and 69% at
  32px. The geometry was extracted from `tico-logo.png` pixel by pixel rather
  than redrawn by hand, so the mark stays the mark and not a memory of it.

- **The wordmark in the title bar picked one theme and was wrong in the
  other.** It was a fixed cyan PNG, left over from the previous palette.
  Repainting it would not have helped: the accent is not one colour but two -
  `#0f766e` on light and `#2dd4bf` on dark, deliberately opposite extremes of
  luminance so each contrasts with its own background. A fixed-colour file can
  only be one of them. The defect was not "the colour is wrong", it was "the
  colour is fixed". It is now inline SVG using `currentColor` against
  `var(--accent)`, measured in the browser at 5.47:1 on white and 9.18:1 on
  the dark canvas, against the 3:1 WCAG asks of a graphical element.

- **A release's installers could land split across two drafts.** All three
  runners called `tauri-action` with the same `tagName`, and the action does
  "find the release for this tag, or create it" - between finding and creating
  there is a window. On 0.3.2 two runners looked before either had created, so
  both created, and the seven installers split across two drafts that nothing
  would ever join. `create-release` now creates once and exports the id; the
  matrix only attaches. The release also stops being a draft someone has to
  remember to publish - but only after the whole matrix finishes, because a
  release published earlier is a download page that lies.

- **A published release could leave the previous one labelled Latest.** That
  label is not cosmetic: `/releases/latest` is what install scripts, badges and
  updaters resolve, so the older version keeps being served. `publish-release`
  now sets `make_latest` explicitly, and a separate workflow claims the label
  for any release published by hand. Release candidates are excluded from both,
  so an `rc` never displaces a stable version.

### Changed

- **The documentation became three texts with declared audiences.** The README
  alone served two readers badly: someone who only wants to use Tico tripped
  over GGUF, quantisation and VRAM with nothing explaining the terms, while
  someone about to touch the code could not find the reasoning behind decisions
  that look strange from outside. `docs/` now holds a user guide, a technical
  reference and an architecture document, each in English and Brazilian
  Portuguese, and the README points at them.

  The user guide was written against a genuinely clean machine: the local
  install, the `.venv` and all of `~/.tico` were removed and Tico reinstalled
  from PyPI, so the `tico doctor` output shown there is what the tool really
  prints before any setup, not an invented example.

  Work plans (`plano-*.md` and `design/`) stay out through `.gitignore`. They
  produced the code and would age into lies the moment it moved on - the rule
  applies to the draft, not to the folder.

- `uv.lock` is now tracked. `check_version_sync.py` counts it among the files
  that must carry the same version, and CONTRIBUTING says to bump them
  together; outside version control neither held, and dependency resolution
  drifted silently between machines.

## [0.3.2] - 2026-12-09

### Changed

- **The desktop shell now follows the reference mockup, and the accent is
  teal.** Cobalt becomes `#0f766e` on light and `#2dd4bf` on dark - chosen by
  measurement, not by eye: 5.47:1 on white, better than the cobalt it replaces,
  and 9.18:1 on the dark canvas. The four navigation tabs became a single
  conversation screen: documents got a named section listing the files
  themselves, and models and settings moved down to the footer. A row visited
  once a week does not deserve eye level, which is what a tab strip gave it.
  The three mode pills became one badge that opens the three options; the
  mockup showed only a static badge, which informs but removes the control,
  and the pills had the opposite defect. No destination became unreachable.

  Not everything in the mockup came with it. The privacy footer stays out -
  the same reassurance appeared three times on one screen, and repetition does
  not build trust, it announces the product's own anxiety. Telemetry stays at
  12px, and "Local files - 2 active" stays split into two separate facts,
  because "active" could mean on disk, in the index, or read by the next
  answer.

- **Settings stopped being a screen and became a dialog, with theme and
  language inside it.** Both were unlabelled icons in the sidebar corner. An
  icon with no word beside it is guesswork, and the person who pays for
  guessing wrong is the one who can least afford to. Nothing in settings is
  read alongside the conversation: you open it, change one thing, and leave.

- **The VRAM verdict moved to the top bar, the detail moved to the models
  screen.** It had been built in the sidebar, where the number that decides
  whether the machine survives the next load competed with the conversation
  list. The reserve zone, the running download and the load button now live
  where someone goes precisely for them. No function was lost and the sidebar
  shed 14 props.

### Added

- **The TICO wordmark is back in the terminal header, with the facts beside
  it.** The mascot had been removed because one-column Block Elements fuse into
  a smudge in a terminal font; the lesson was about stroke width, not about
  having a mark at all. Two-column strokes stay separable at any sane font
  size, and a narrow terminal still gets the single line.

- **The app's first modal, and with it a keyboard contract written once.**
  `aria-modal` declares that everything behind is inert - that is a claim, not
  a mechanism: nothing stops Tab from walking out into the page the dialog just
  declared unreachable. The focus trap is what makes the claim true, and its
  rule lives in `focusTrap.ts`, tested without a DOM. Only the two edges are
  special, because in the middle the browser already does the right thing and
  intercepting would break the order the user knows. On close, focus returns to
  the button that opened it.

### Fixed

- **A focus-return bug that only a real browser would show.** Closing the
  dialog dropped focus on the body, sending keyboard users back to the top of
  the page with the whole bar to cross again. `element.click()` dispatches the
  event without moving focus - a test artifact, but one that exposes a real
  failure, because Safari also does not focus a button on mouse click, and Tico
  runs on WKWebView on macOS. The fix is not inside the dialog: the opening
  button claims its own focus, one line, and both cases are covered.

- **An orphan-key guard that could never fail.** The scan for declared but
  unused i18n keys used a template literal holding `\b${key}\b`, where
  `\b` is U+0008, a backspace - not a word boundary. The regex could not match
  anything, so the test passed vacuously. With the escape fixed, the exception
  list now polices itself: an exception that goes stale and that nobody removes
  is how an allowlist rots - it stops listing known cases and starts listing
  what nobody checked. The first run after the fix found exactly such an entry.

## [0.3.1] - 2026-12-09

### Changed

- **Windows autostart now uses the user's own `Run` key instead of the Task
  Scheduler.** Registering a scheduled task can be refused outright, and on the
  machine where this was found no task could be created at all - not even a
  six-line one opening Notepad, neither in the root folder nor in a subfolder
  of its own - while the folder's ACL plainly granted write to Authenticated
  Users. Group policy, MDM or security software sits above that ACL. Since the
  autostart prompt closes every `tico setup`, the failure met users on the
  default path. `HKCU\...\CurrentVersion\Run` cannot be refused that way: it
  is the user's own hive, and it is what Docker Desktop, Steam and Chrome use.
  Uninstalling still deletes a task left by an older version, so upgrading does
  not leave two entries starting the daemon twice.

  The price is honest: the `Run` key does not restart the daemon if it crashes,
  which the scheduler did. It also partly took that back, ending tasks with
  `TerminateProcess` and leaving `llama-server` orphaned with gigabytes of
  weights resident. The install message now states which guarantee you get.

### Added

- **`tico-daemon`, an entry point built without a console.** A `Run` key value
  pointing at the ordinary `tico.exe` would flash a console window at every
  sign-in, because it is a console executable; `[project.gui-scripts]` builds
  this one into the Windows GUI subsystem instead. That subsystem hands the
  process no standard streams, so the entry point redirects `stdout` and
  `stderr` to `~/.tico/logs/daemon.log` before importing anything that logs -
  line-buffered, so a hang does not swallow the lines that explain it, and
  appended, so a restart does not erase the previous crash.

### Fixed

- **The `<UserId>` added to the scheduled task in 0.3.0 fixed nothing.** It was
  a plausible reading of "Access denied" that was never tested against a
  minimal task, which would have refuted it in a minute. Both the XML and the
  helper that built it are gone.

## [0.3.0] - 2026-12-09

### Added

- **`tico --version` and `-V`.** Only the `version` subcommand existed, so the
  form every other CLI on the machine accepts answered "No such option:
  --version (Possible options: --verbose)". The flag is eager, so it prints
  and exits during parsing - it never reaches the chat the bare command now
  opens.

### Changed

- **Bare `tico` opens the chat** instead of printing help, the way `claude`,
  `codex` and `agy` behave. `tico --help` still lists every command, and
  `tico chat` keeps working.

### Fixed

- **The CLI told Rich it was not a terminal, on every ordinary run.**
  `force_terminal` is a tri-state — `True` forces a terminal, `None`
  auto-detects, `False` forces *not* a terminal — and the console was built
  with the boolean `color == "always"`, so any run without `--color always`
  passed `False`. Rich therefore emitted no ANSI at all, and `Live` never
  animated: a progress bar painted only its final line, after the download it
  was meant to show had already finished. This is why `tico setup` looked
  frozen even once its callback was fixed, and why the whole interface has
  been monochrome.
- **`tico setup` looked frozen for the whole download.** The progress callback
  ignored every update whose `total` was not positive, so a server that omits
  `content-length` left the bar at zero from start to finish — measured at
  28 MB/s while the screen showed nothing. It now advances with real bytes and
  keeps the bar indeterminate, since a percentage without a denominator would
  be invented. Without a terminal to animate, a line is logged every few
  seconds: a multi-GB download that prints only "Iniciando" and "Concluido" is
  indistinguishable from one that hung, and people were killing the install.
- **An English sentence inside a Portuguese panel.** The HTTP boundary
  forwarded `str(exc)` and dropped the error's `code`, even though
  `tico_llm.core.errors` carries one precisely so a UI can look up its own
  wording. Failures now answer with `{"code", "message"}`, and the desktop app
  translates the code, falling back to the daemon's English only for codes it
  does not know. The shell's own bootstrap messages are translated the same
  way, by code rather than by forwarding its text.
- **The desktop app blamed the daemon for its own deadline.** `STARTUP_TIMEOUT`
  allowed 25 s, which a cold daemon can exceed on a machine busy pulling
  gigabytes of weights; the app then reported that it "never became ready". The
  deadline is now 90 s, and the message says to wait when a download is running.
- **Autostart failed with "Access denied" on every install without admin.**
  The Task Scheduler definition declared no `<UserId>`, so the scheduler read
  it as a machine-wide task, and registering one in the root folder requires
  elevation. It now names the account running the install, which makes it a
  personal task an unprivileged user may register. The prompt offering
  autostart closes every `tico setup`, so this failed on the default path.
- **`tico setup` claimed to have downloaded a file it already had.** Closing a
  bar needs a denominator, and `mark_done` invented `total=1` when nothing had
  been transferred - printing `100% 1/1 bytes ?` for a cached binary. A task
  that never received a real total now loses its bar and keeps only its line.
- **The `tico version` tagline was hardcoded in Portuguese**, so an English run
  printed a Portuguese line under an English interface.
- **Three pt-BR strings were the English text copied over** — the hardware
  panel title, the backend row and the daemon's listening line. A test now
  fails on any new pt-BR value identical to its English original, with the
  genuinely shared technical terms listed explicitly, and on any key defined
  in one table and missing from the other.

- **The recommender offered an unusably slow model to hosts with a lot of RAM
  and a small GPU.** It ranked plans by `quality_score` alone, and since every
  catalogued model has a distinct score, the ranking tuple never tied — the
  `gpu_bonus` written to prefer full offload was dead code that never ran. On
  48 GB of RAM with a 4 GB card it returned the 32B: 6 of its 64 layers reach
  the GPU and ~18 GB of weights stay in CPU, which `fits_safely` happily
  accepts because fitting in memory and being usable are different questions.
  Plans now carry a `speed_class` of `fast`, `moderate` or `slow`, derived
  from the weights left in CPU — generation reads each active weight once per
  token, so that is what sets the floor on latency. The recommender prefers
  anything that is not `slow`, falling back to the best available when every
  plan is. It is a class and not a predicted tok/s on purpose: the prediction
  would need the host's real memory bandwidth, and a precise-looking number
  nobody measured is worse than an honest bucket. Hardware that can genuinely
  run a 32B is unaffected — full offload leaves nothing in CPU and stays
  `fast`.

## [0.2.0] - 2026-12-09

### Fixed

- **A chat sent during a model download hung for 300 s.** `start()` holds the
  runtime lock for the whole download, so every request queued behind it until
  the timeout. The router now reads the download state before taking the lock
  and refuses in 91 ms with an explanation.
- **Empty error messages.** Several network exceptions render as an empty
  `str(exc)`, so the interface showed a failure with no text at all.
  `errors.describe(exc)` falls back to the exception's type and context.
- **The desktop app could not be built on a Windows host without MSVC.** The
  `cdylib` crate type exports every public symbol, overrunning the PE export
  table under llvm-mingw — 88869 symbols against a 16-bit maximum of 65535.
  `crate-type` is now `["rlib"]`, which is all `main.rs` needs; the mobile
  crate types return alongside an iOS or Android target.
- **The 7B, 14B and 32B models could not be downloaded at all.** Their catalog
  entries named `qwen2.5-{7,14,32}b-instruct-q4_k_m.gguf` in the official Qwen
  repositories, which publish that quantization only as shards, so every
  download returned 404. They now point at `bartowski`, which publishes a
  single file — the same source the 1B and Gemma entries already used. Anyone
  on 0.1.0 who picked a 7B or larger model hit this.

### Added

- **Pinned model revisions and digests.** Every catalogued model now carries a
  full commit SHA in `hf_revision` and the file's `sha256`. `hf_revision`
  interpolates into HuggingFace's `/resolve/` path, so `main` let a repository
  serve different bytes tomorrow under the same URL; pinned as a pair, the
  revision names the commit the digest was taken from. The digest is recorded
  in a public, dated commit, so a later substitution at the origin becomes a
  refused download instead of a silent acceptance.
- **`scripts/sync_model_digests.py`**, which resolves both fields from the
  HuggingFace API without downloading any weights — a Git LFS pointer's `oid`
  *is* the file's SHA-256. `--check` fails when the catalog is stale, and runs
  weekly in CI, which is the only check that can see a file disappear upstream.
- **Download progress, visible in both interfaces.** `RuntimeStatus` carries a
  `DownloadProgress`, polled from `/api/status`, which never takes the runtime
  lock. The TUI rewrites a single notice line and the desktop app shows a bar
  inside the memory card. Without a content-length neither invents a
  percentage and both show bytes instead, because a bar that lies reads as a
  bar that is stuck.
- **Block-paced streaming.** At the few tokens per second a CPU-bound model
  produces, painting each fragment as it arrives reads as stuttering. Text is
  now emitted in blocks, with a held-block indicator so a deliberate pause is
  not mistaken for a hang. `desktop/src/streamPacing.ts` is a port of
  `tico_llm/cli/stream_pacing.py`, and CI runs both test suites so they cannot
  drift apart.
- **Windows Job Object.** `llama-server` is now assigned to a job created with
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so the kernel kills it when the daemon
  dies — including on a crash or `taskkill /f`, where no cleanup code of ours
  would run. The recorded-PID sweep remains as a fallback: it still covers
  processes orphaned by a Tico that predates this change.

### Changed

- TUI polish: a scrollable sidebar, a conversation list that redraws only when
  it actually changes, focus returning to the composer after a click or a
  button, and slash-command completion no longer cut off at 8 entries.

## [0.1.0] - 2026-12-08

First public release.

### Added

- **Autostart.** `tico service install | uninstall | status` registers the
  daemon as a per-user agent: a `systemctl --user` unit on Linux (with
  `--linger` for true boot start), a LaunchAgent on macOS, and a Task Scheduler
  task on Windows. `tico setup` offers it at the end, so setup runs once.
  Autostart launches only the FastAPI daemon; `llama-server` and the weights
  are still loaded on first use.
- **Stale process recovery.** A `llama-server` orphaned by an unclean shutdown
  is detected and killed on the next start, matching a recorded PID against the
  executable name *and* its location under the data directory, so a recycled
  PID is never killed by mistake.
- **Release automation.** Tagging `v*` runs `release.yml`: it refuses a tag that
  disagrees with the manifests, publishes to PyPI via Trusted Publishing (OIDC,
  no stored token), and attaches unsigned desktop installers for the three
  platforms to a draft GitHub Release.

- Local-first OpenAI-compatible daemon, anti-swap hardware planning, hybrid
  free-cloud router, SQLite FTS5 RAG, Typer CLI with a Textual TUI, and a
  Tauri v2 + React desktop app.
- **Daemon authentication.** A non-loopback bind now requires a bearer token.
  The token is generated into `~/.tico/daemon_token` (`0600`) or taken
  from `TICO_AUTH_TOKEN`. `serve --no-auth` is refused on an exposed host.
- **DNS-rebinding guard.** A loopback daemon rejects requests whose `Host`
  header is a registrable domain.
- **Download integrity.** GGUF downloads are verified against the catalog's
  `sha256` or the digest HuggingFace advertises. The `llama-server` archive has
  no published checksum, so its digest is recorded on first download and a
  later change is refused. `--allow-unverified` opts out explicitly.
- **Pinned model revisions.** `ModelSpec.hf_revision` makes a download
  reproducible; `resolve/main` is a mutable ref.
- **Path confinement.** On an exposed daemon, `POST /api/rag/ingest/path` is
  restricted to roots listed in `TICO_RAG_ROOTS`.
- **Service identity.** `/health` reports `service` and `auth_required`, so a
  client can tell Tico from whatever else holds port 8000.
- **CLI localization.** `tico_llm/cli/i18n.py` provides English and Brazilian
  Portuguese for the command surface, selected by `TICO_LANG` or the
  system locale. English is the default.
- **Desktop localization.** Language toggle (PT/EN) wired to `src/i18n.ts`.
- **Desktop bootstrap diagnostics.** Named failures (`port_in_use`,
  `remote_unreachable`, `not_installed`, `startup_failed`) shown in the UI
  instead of an empty screen.
- **Content Security Policy** enabled in the Tauri app, with a separate
  development policy.
- `py.typed`, so type information reaches consumers of the package.
- Project documentation: `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`,
  `CODE_OF_CONDUCT.md`, bilingual READMEs, issue and PR templates.
- Continuous integration across Linux/macOS/Windows and Python 3.11–3.13, plus
  frontend and Rust checks.
- `scripts/check_version_sync.py`, which fails when the Tauri manifests drift
  from `pyproject.toml`.
- Full application icon set generated from the Tico mascot.

### Changed

- `tico_llm.__version__` now reads package metadata instead of a hardcoded
  literal, and the outbound `User-Agent` derives from it.
- `tico_llm/core/` raises typed exceptions from `core/errors.py` with English
  messages; wording and translation belong to the presentation layers.
- The desktop app resolves the daemon URL and token through the Rust shell at
  runtime rather than a build-time environment variable.
- The Tauri shell now reaps the daemon on window destruction as well as app
  exit.

### Fixed

- **Tico answered in Portuguese regardless of locale.** The RAG system prompt
  was written only in Portuguese, and it is the one part of the prompt the user
  never writes, so it fixed the answer's language for everyone. The instruction
  and its citation labels now follow the active locale.
- **The interactive session ignored `TICO_LANG`.** The command surface was
  translated but the chat REPL and the Textual TUI were not, so an
  English-locale user got a mixed-language interface. `render_error` and
  `render_warning` had their labels hardcoded too, which leaked Portuguese into
  every command's errors.
- **The pt-BR catalog was written without diacritics.** All original strings are
  now spelled correctly.

- **Archive extraction.** Containment is checked per path component
  (`.../bin` no longer matches `.../bin-evil`), and tar extraction uses the
  `data` filter, which blocks escaping symlinks, device nodes and setuid bits.
- **Credential leakage.** Upstream provider error bodies are redacted before
  reaching logs or the UI.
- **Secret permissions.** `~/.tico/` is `0700` and `config.json` is `0600`
  on POSIX.
- **Silent config loss.** An unreadable `config.json` is now logged instead of
  silently replaced by defaults.
- **Daemon misidentification.** The desktop app no longer adopts an arbitrary
  process listening on port 8000 as the daemon.
- **Windows build.** `icons/icon.ico` was missing, so `tauri-build` could not
  produce a Windows binary at all.
- **IPv6 endpoints.** `http://[::1]:8000` is parsed correctly by the desktop
  shell.
- A local variable named `copy` shadowed the i18n dictionary in the desktop
  streaming callbacks.

[0.4.0]: https://github.com/masteryogo/tico-llm/releases/tag/v0.4.0
[0.3.3]: https://github.com/masteryogo/tico-llm/releases/tag/v0.3.3
[0.3.2]: https://github.com/masteryogo/tico-llm/releases/tag/v0.3.2
[0.3.1]: https://github.com/masteryogo/tico-llm/releases/tag/v0.3.1
[0.3.0]: https://github.com/masteryogo/tico-llm/releases/tag/v0.3.0
[0.2.0]: https://github.com/masteryogo/tico-llm/releases/tag/v0.2.0
[0.1.0]: https://github.com/masteryogo/tico-llm/releases/tag/v0.1.0
