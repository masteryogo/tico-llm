"""A download started by the daemon must be visible, and must not block chat.

Switching to a model that is not on disk used to produce a chat request that
hung for its full read timeout and then failed with an empty message. Two
separate defects met there: nothing reported the download, and `start()` holds
the runtime lock for its whole duration, so anything that waited to find out
waited out the download itself.
"""

from __future__ import annotations

import pytest

from tico_llm.core.errors import ModelNotDownloadedError, describe
from tico_llm.core.local_runtime import DownloadProgress, RuntimeStatus


def test_progress_reports_a_fraction() -> None:
    p = DownloadProgress(
        model_id="qwen2.5-7b-q4", downloaded_bytes=171_704_320, total_bytes=4_683_000_000
    )
    assert p.fraction is not None
    assert 0.03 < p.fraction < 0.04


def test_progress_without_a_content_length_has_no_fraction() -> None:
    """Some servers stream without content-length; a made-up percentage is worse
    than none, because a bar that lies is read as a bar that is stuck."""
    assert DownloadProgress(model_id="x", downloaded_bytes=1024).fraction is None


def test_a_fraction_never_exceeds_one() -> None:
    """Resumed downloads can report more bytes than the ranged response declared."""
    p = DownloadProgress(model_id="x", downloaded_bytes=200, total_bytes=100)
    assert p.fraction == 1.0


def test_status_carries_the_download_when_there_is_one() -> None:
    """Clients poll /api/status; the field is what makes the work visible at all."""
    assert RuntimeStatus().model_dump()["download"] is None
    busy = RuntimeStatus(download=DownloadProgress(model_id="qwen2.5-7b-q4"))
    assert busy.model_dump()["download"]["model_id"] == "qwen2.5-7b-q4"


@pytest.mark.asyncio
async def test_chat_refuses_while_a_download_is_in_flight() -> None:
    """Refusing immediately beats blocking on the lock for several gigabytes.

    The message must name the model and the progress: 'try again later' with no
    quantity is indistinguishable from a hang, which is what this replaces.
    """
    from tico_llm.core.router import HybridRouter

    class FakeRuntime:
        download_progress = DownloadProgress(
            model_id="qwen2.5-7b-q4", downloaded_bytes=50, total_bytes=100
        )
        is_ready = False
        active_model_id = None

    router = object.__new__(HybridRouter)
    router.local_runtime = FakeRuntime()  # type: ignore[assignment]

    with pytest.raises(ModelNotDownloadedError) as caught:
        await HybridRouter._ensure_local_ready(router, "qwen2.5-7b-q4")

    text = describe(caught.value)
    assert "qwen2.5-7b-q4" in text
    assert "50%" in text
