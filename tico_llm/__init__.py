"""Tico: Local-first lightweight LLM daemon, hybrid router, and RAG."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version

try:
    __version__ = _version("tico-llm")
except PackageNotFoundError:  # running from a source tree without an install
    __version__ = "0.0.0+unknown"

#: Value sent as the HTTP ``User-Agent`` by every outbound request.
USER_AGENT = f"tico/{__version__}"

__all__ = ["USER_AGENT", "__version__"]
