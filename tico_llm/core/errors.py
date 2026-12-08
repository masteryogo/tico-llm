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
