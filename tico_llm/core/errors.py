"""Typed exceptions for the Tico core.

The core is a library: it raises machine-readable errors in English and leaves
wording and translation to the presentation layers (``tico_llm.cli`` and the
desktop app). Each exception carries a ``code`` so a UI can look up its own
message instead of matching on English text.
"""

from __future__ import annotations


class TicoError(Exception):
    """Base class for every error Tico raises on purpose."""

    code = "tico_error"

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        return f"{self.message} {self.hint}" if self.hint else self.message


class RuntimeNotReadyError(TicoError):
    """The local llama-server is not running or has not finished loading."""

    code = "runtime_not_ready"


class BinaryNotFoundError(TicoError):
    """No llama-server binary is installed or available for this platform."""

    code = "binary_not_found"


class ModelNotFoundError(TicoError):
    """The requested model id is absent from the catalog."""

    code = "model_not_found"


class ModelNotDownloadedError(TicoError):
    """The model exists in the catalog but its weights are not on disk."""

    code = "model_not_downloaded"


class ModelInUseError(TicoError):
    """The weights are loaded, or being fetched, so they cannot be removed.

    Windows refuses to delete a file another process holds open, and a
    half-fetched ``.part`` is being appended to; refusing up front gives the
    person a sentence instead of a system error code.
    """

    code = "model_in_use"


def describe(exc: BaseException) -> str:
    """Human-readable text for an exception, never empty.

    ``str()`` on several exceptions people actually hit is the empty string -
    ``httpx.ReadTimeout`` among them, which is what a daemon downloading a
    multi-gigabyte model produces in the client. Rendered straight into a
    message template, that yields "Daemon connection error: ``": a report that
    something failed, with nothing whatsoever about what.

    Falling back to the class name is not a great message, but it names the
    failure, and the name of the failure is the one thing the user needs in
    order to search for it or tell someone about it.
    """
    text = str(exc).strip()
    if text:
        return text
    cause = exc.__cause__ or exc.__context__
    if cause is not None:
        nested = str(cause).strip()
        if nested:
            return f"{type(exc).__name__}: {nested}"
    return type(exc).__name__
