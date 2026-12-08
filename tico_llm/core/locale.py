"""Which language Tico speaks, resolved once per process.

This lives in ``core`` rather than ``cli`` because the daemon needs it too: the
RAG layer builds a system prompt and must ask the model to answer in the user's
language. Keeping it here means ``core`` never has to import from ``cli``, which
would invert the dependency between the engine and its presentation layers.

``cli.i18n`` re-exports everything below, so the CLI keeps its single import.
"""

from __future__ import annotations

import locale as _locale
import os
from typing import Final, Literal

Locale = Literal["en", "pt-BR"]

LANG_ENV_VAR: Final = "TICO_LANG"
DEFAULT_LOCALE: Final[Locale] = "en"

#: Environment variables consulted, in order, when TICO_LANG is unset.
_SYSTEM_VARS: Final = ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")


def normalize(raw: str | None) -> Locale | None:
    """Map an environment or system locale string onto a supported locale."""
    if not raw:
        return None
    tag = raw.strip().replace("_", "-").lower()
    if tag.startswith("pt"):
        return "pt-BR"
    if tag.startswith("en"):
        return "en"
    return None


def detect_locale() -> Locale:
    """Resolve the language from TICO_LANG, then the system locale."""
    explicit = normalize(os.environ.get(LANG_ENV_VAR))
    if explicit:
        return explicit
    for var in _SYSTEM_VARS:
        found = normalize(os.environ.get(var))
        if found:
            return found
    try:
        system, _ = _locale.getlocale()
    except (ValueError, TypeError):  # pragma: no cover - platform dependent
        system = None
    return normalize(system) or DEFAULT_LOCALE


_active: Locale = detect_locale()


def active_locale() -> Locale:
    """The locale in force for this process."""
    return _active


def set_locale(value: Locale) -> None:
    """Switch the active locale. Mainly for tests and ``--lang``.

    ``cli.i18n`` wraps this to swap its message catalog at the same time; call
    that one from the CLI so the two never drift apart.
    """
    global _active
    _active = value
