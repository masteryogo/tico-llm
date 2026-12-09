"""An error message must always say something.

A timeout on a daemon that is quietly downloading several gigabytes is the
likeliest failure a Tico user will ever see, and it is exactly the one whose
``str()`` is empty.
"""

from __future__ import annotations

import httpx

from tico_llm.core.errors import TicoError, describe


def test_an_empty_exception_still_names_itself() -> None:
    """``httpx.ReadTimeout`` stringifies to "", which rendered into the message
    template produced "Daemon connection error: ``" - a report that something
    failed, carrying nothing about what."""
    assert describe(httpx.ReadTimeout("")) == "ReadTimeout"


def test_a_real_message_is_passed_through() -> None:
    """The fallback must never displace text the exception already carries."""
    assert describe(httpx.ConnectError("connection refused")) == "connection refused"


def test_an_empty_exception_borrows_its_cause() -> None:
    """A wrapper with no message of its own should still surface the reason."""
    try:
        try:
            raise ValueError("port 8000 is closed")
        except ValueError as inner:
            raise httpx.ReadTimeout("") from inner
    except httpx.ReadTimeout as exc:
        assert describe(exc) == "ReadTimeout: port 8000 is closed"


def test_tico_errors_keep_their_hint() -> None:
    """TicoError composes message and hint in __str__; describe must not lose it."""
    err = TicoError("Model is not downloaded.", hint="Run `tico pull`.")
    assert describe(err) == "Model is not downloaded. Run `tico pull`."
