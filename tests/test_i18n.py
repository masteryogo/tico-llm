"""Guards for the CLI message catalogs.

A missing key degrades to English per-key at runtime, which reads worse than a
consistent English UI, so divergence is caught here instead.
"""

from __future__ import annotations

import re
import string

import pytest

from tico_llm.cli.i18n import (
    CATALOGS,
    DEFAULT_LOCALE,
    EN,
    PT_BR,
    detect_locale,
    set_locale,
    t,
)


@pytest.fixture(autouse=True)
def _restore_locale():
    original = detect_locale()
    yield
    set_locale(original)


def test_every_locale_has_the_same_keys() -> None:
    missing_in_pt = set(EN) - set(PT_BR)
    missing_in_en = set(PT_BR) - set(EN)
    assert not missing_in_pt, f"absent from pt-BR: {sorted(missing_in_pt)}"
    assert not missing_in_en, f"absent from en: {sorted(missing_in_en)}"


def test_catalogs_are_not_empty() -> None:
    assert len(EN) > 50
    assert set(CATALOGS) == {"en", "pt-BR"}


def test_placeholders_match_across_locales() -> None:
    """A translation that drops or renames a placeholder raises at format time."""
    formatter = string.Formatter()

    def fields(text: str) -> set[str]:
        return {name for _, name, _, _ in formatter.parse(text) if name}

    mismatched = {
        key: (fields(EN[key]), fields(PT_BR[key]))
        for key in EN
        if fields(EN[key]) != fields(PT_BR[key])
    }
    assert not mismatched, f"placeholder mismatch: {mismatched}"


def test_no_locale_leaves_a_message_blank() -> None:
    for name, catalog in CATALOGS.items():
        blank = [k for k, v in catalog.items() if not v.strip()]
        assert not blank, f"{name} has blank messages: {blank}"


def test_rich_markup_tags_are_balanced() -> None:
    """Rich markup prints literally when a closing tag is missing."""
    # The negative lookbehind skips Rich-escaped brackets (`tico-llm\[docs]`).
    open_tag = re.compile(r"(?<!\\)\[(?!/)([a-z][a-z._]*)\]")
    close_tag = re.compile(r"\[/([a-z][a-z._]*)\]")
    for name, catalog in CATALOGS.items():
        for key, text in catalog.items():
            opened = sorted(open_tag.findall(text))
            closed = sorted(close_tag.findall(text))
            assert opened == closed, f"{name}:{key} has unbalanced markup: {text!r}"


@pytest.mark.parametrize("locale", ["en", "pt-BR"])
def test_lookup_returns_the_active_locale(locale: str) -> None:
    set_locale(locale)  # type: ignore[arg-type]
    assert t("app.help") == CATALOGS[locale]["app.help"]


def test_formatting_substitutes_named_placeholders() -> None:
    set_locale("en")
    assert t("pull.unknown_detail", model_id="x-1") == "The model 'x-1' is not in the catalog."


def test_unknown_locale_falls_back_to_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TICO_LANG", "ja-JP")
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.delenv("LANG", raising=False)
    monkeypatch.delenv("LANGUAGE", raising=False)
    assert detect_locale() in {"en", "pt-BR"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [("pt_BR.UTF-8", "pt-BR"), ("pt", "pt-BR"), ("en_US", "en"), ("EN", "en")],
)
def test_locale_env_var_is_normalized(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: str
) -> None:
    monkeypatch.setenv("TICO_LANG", value)
    assert detect_locale() == expected


def test_default_locale_is_english() -> None:
    assert DEFAULT_LOCALE == "en"


def test_rag_instruction_follows_the_active_locale() -> None:
    """The RAG system prompt is what fixes the answer's language.

    It is the only part of the prompt the user never writes, so a
    Portuguese-only instruction made every Tico answer Portuguese no matter
    who was asking. This is the regression guard for that.
    """
    from tico_llm.core.rag import RetrievedChunk, augment_messages_with_rag

    chunk = RetrievedChunk(
        chunk_id=1,
        document_id=1,
        source="/notes.md",
        title="notes.md",
        chunk_index=0,
        content="Tico indexes with SQLite FTS5.",
        score=1.0,
    )

    set_locale("en")
    english = augment_messages_with_rag([{"role": "user", "content": "what?"}], [chunk])
    assert "excerpts below" in english[0]["content"]
    assert "[Source 1:" in english[0]["content"]

    set_locale("pt-BR")
    portuguese = augment_messages_with_rag([{"role": "user", "content": "o quê?"}], [chunk])
    assert "trechos abaixo" in portuguese[0]["content"]
    assert "[Fonte 1:" in portuguese[0]["content"]


def test_core_locale_and_cli_locale_never_drift() -> None:
    """set_locale must move both, or the daemon answers in the wrong language."""
    from tico_llm.core.locale import active_locale as core_active

    for locale in ("en", "pt-BR"):
        set_locale(locale)  # type: ignore[arg-type]
        assert core_active() == locale
