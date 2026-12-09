"""Paint a slow token stream in rhythmic blocks instead of token by token.

Why
---
On a machine where the model runs mostly on CPU, generation lands around four
tokens per second. Painting each token as it arrives puts a three-character
fragment on screen every 250 ms, at irregular intervals - the eye reads that as
stuttering, and a stuttering stream reads as a hung one.

Holding a few tokens and painting them together does not make generation any
faster. It makes the *cadence* legible: fewer, larger, more evenly spaced
updates. The same text, read as flowing rather than as faltering.

The cost, and what it buys back
-------------------------------
Buffering delays the first visible token, and the first token is the most
valuable one in the whole stream: it is what tells the user it worked. So the
first token is never held. Nor is the buffer allowed to hold anything for
longer than ``max_hold_s`` - without that ceiling, a model that slows down near
the end of its context would leave the interface frozen waiting for a token
count that is not coming, which is precisely the failure this is meant to cure.

A paragraph break flushes immediately too. Holding text past a ``\n\n`` makes
the structure of an answer appear later than its content, so headings and list
items arrive visibly out of step with the prose around them.

Above ``bypass_tps`` the pacer disables itself. A fast stream is already fluid;
batching it would impose an artificial stutter on something that had none.

Pure Python, no Textual and no I/O, so the timing rules can be tested with an
injected clock instead of by sleeping.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Final

#: Tokens held before a flush. At roughly four tokens per second this yields a
#: block a little over a second - the cadence this module exists to produce.
DEFAULT_BLOCK: Final = 5

#: Never hold anything longer than this, whatever the block size says.
DEFAULT_MAX_HOLD_S: Final = 1.2

#: Above this rate the stream is fluid on its own and the pacer steps aside.
DEFAULT_BYPASS_TPS: Final = 15.0

#: Tokens used to estimate the current rate.
_RATE_WINDOW: Final = 8


class PacedEmitter:
    """Buffer tokens and release them in blocks.

    Feed every token to :meth:`feed`; paint whatever it returns. Call
    :meth:`flush` once the stream ends, and paint that too - it is the only way
    the tail of a response ever reaches the screen.
    """

    def __init__(
        self,
        block: int = DEFAULT_BLOCK,
        max_hold_s: float = DEFAULT_MAX_HOLD_S,
        bypass_tps: float = DEFAULT_BYPASS_TPS,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._block = max(1, block)
        self._max_hold_s = max_hold_s
        self._bypass_tps = bypass_tps
        self._now = now

        self._buf: list[str] = []
        self._held_since: float | None = None
        self._arrivals: list[float] = []
        self._seen_first = False

    @property
    def holding(self) -> bool:
        """Whether text is waiting to be painted - drive the ``...`` with this."""
        return bool(self._buf)

    def observed_tps(self) -> float:
        """Tokens per second over the recent window, or 0.0 before it fills."""
        if len(self._arrivals) < 2:
            return 0.0
        span = self._arrivals[-1] - self._arrivals[0]
        if span <= 0:
            return 0.0
        return (len(self._arrivals) - 1) / span

    def feed(self, token: str) -> str | None:
        """Accept a token; return text to paint now, or None to keep waiting."""
        if not token:
            return None

        now = self._now()
        self._arrivals.append(now)
        if len(self._arrivals) > _RATE_WINDOW:
            del self._arrivals[0]

        # The first token is the signal that generation started. It never waits.
        if not self._seen_first:
            self._seen_first = True
            return token

        if self.observed_tps() >= self._bypass_tps:
            # Fast stream: emit directly, and carry out anything already held so
            # the tail of a slow opening is not stranded behind the switch.
            if self._buf:
                return self._drain() + token
            return token

        self._buf.append(token)
        if self._held_since is None:
            self._held_since = now

        if token.endswith("\n\n") or "\n\n" in token:
            return self._drain()
        if len(self._buf) >= self._block:
            return self._drain()
        if now - self._held_since >= self._max_hold_s:
            return self._drain()
        return None

    def due(self) -> str | None:
        """Flush if the hold ceiling has passed with no new token.

        ``feed`` only runs when a token arrives, so a stream that stalls would
        otherwise hold its buffer indefinitely. Call this from a timer.
        """
        if not self._buf or self._held_since is None:
            return None
        if self._now() - self._held_since >= self._max_hold_s:
            return self._drain()
        return None

    def flush(self) -> str:
        """Return everything still held. Always call this at end of stream."""
        return self._drain() if self._buf else ""

    def _drain(self) -> str:
        text = "".join(self._buf)
        self._buf.clear()
        self._held_since = None
        return text
