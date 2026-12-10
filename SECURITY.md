# Security Policy

## Supported versions

Tico is pre-1.0. Only the latest release on `main` receives security
fixes.

| Version | Supported |
| --- | --- |
| 0.3.x | ✅ |
| < 0.3 | ❌ |

## Reporting a vulnerability

> [!WARNING]
> **Please do not open a public issue for a security problem.**

Use GitHub's private vulnerability reporting:
[Report a vulnerability](https://github.com/masteryogo/tico-llm/security/advisories/new).
This creates a private advisory visible only to the maintainers.

Please include:

- What an attacker can do, and what they need to start (local user? network
  access? a crafted file?).
- Reproduction steps, ideally a minimal script.
- Affected version and platform.

You can expect an acknowledgement within **7 days** and an assessment within
**30 days**. If a fix is warranted, the advisory stays private until a patched
release exists, and you will be credited unless you ask otherwise.

## What is in scope

Tico runs locally and downloads and executes third-party binaries, so the
interesting surface is concentrated:

- **Daemon authentication** — a way to reach `/api/*` or `/v1/*` on an exposed
  bind without a valid token, or to make the daemon accept a non-loopback bind
  without authentication.
- **Download integrity** — defeating the SHA-256 verification of weights, or
  the trust-on-first-use check on the `llama-server` archive.
- **Archive extraction** — writing outside the data directory through a crafted
  zip or tar (path traversal, symlinks, device nodes).
- **Path confinement** — reading files outside `TICO_RAG_ROOTS` on an
  exposed daemon.
- **Secret handling** — API keys leaking into logs, error messages, telemetry
  or outbound requests.
- **Desktop shell** — making the app talk to a non-Tico service, or
  bypassing the Content Security Policy.

## What is out of scope

- **An unauthenticated daemon on `127.0.0.1`.** This is documented, intentional
  behaviour: the caller is already a local user with access to the same files
  the daemon reads. If you can reach loopback, you already have the data.
- **API keys stored in clear text** in `~/.tico/config.json`. The file is
  `0600` and the directory `0700` on POSIX; protecting against an attacker who
  is already running as your user is not a goal. OS keyring support is a
  welcome feature request, not a vulnerability report.
- **Model output.** Hallucinations, unsafe content or prompt injection in a
  response from a model you chose to run.
- **Vulnerabilities in llama.cpp, FastAPI or other dependencies.** Report those
  upstream; tell us if Tico's use makes an upstream issue meaningfully
  worse.
- Findings from automated scanners without a demonstrated impact.

## Hardening notes for operators

If you expose the daemon beyond loopback:

1. A bearer token is mandatory and cannot be disabled — keep it that way.
2. Set `TICO_RAG_ROOTS` explicitly; filesystem ingestion is disabled until
   you do.
3. Terminate TLS in front of the daemon. It speaks plain HTTP, so the token
   travels in the clear otherwise.
4. Run it as a dedicated, unprivileged user. It starts subprocesses and writes
   to its data directory.
