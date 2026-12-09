# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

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
- **Windows Job Object.** `llama-server` is now assigned to a job created with
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so the kernel kills it when the daemon
  dies — including on a crash or `taskkill /f`, where no cleanup code of ours
  would run. The recorded-PID sweep remains as a fallback: it still covers
  processes orphaned by a Tico that predates this change.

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

[0.1.0]: https://github.com/masteryogo/tico-llm/releases/tag/v0.1.0
