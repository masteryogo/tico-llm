## What this changes

<!-- One or two sentences. Link the issue it closes, if any. -->

Closes #

## Why

<!-- The problem this solves. Skip if the issue already explains it. -->

## How it was verified

<!-- What you actually ran, not what should pass. Paste relevant output. -->

- [ ] `pytest`
- [ ] `ruff check tico_llm tests scripts`
- [ ] `desktop`: `npm run typecheck && npm run lint && npm run build`
- [ ] `desktop/src-tauri`: `cargo fmt --check && cargo clippy && cargo test --lib`
- [ ] Tried it by hand (say on which OS)

## Checklist

- [ ] Behaviour changes are covered by a test
- [ ] User-facing strings go through `i18n` (`tico_llm/cli/i18n.py` or `desktop/src/i18n.ts`), in **both** locales
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] Touched a [security-sensitive area](../CONTRIBUTING.md#security-sensitive-areas)? Say so here and explain the reasoning.
