"""Timing rules of the paced token emitter.

Every test drives an injected clock, so the ceilings are verified exactly and
in microseconds rather than by sleeping through them.
"""

from __future__ import annotations

from tico_llm.cli.stream_pacing import PacedEmitter


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def test_the_first_token_is_never_held() -> None:
    """The first token is what tells the user generation started.

    Delaying it to fill a buffer trades the single most informative moment of
    the stream for cadence the user cannot yet perceive, because there is
    nothing on screen to compare it against.
    """
    clock = FakeClock()
    pacer = PacedEmitter(block=5, now=clock)

    assert pacer.feed("Olá") == "Olá"
    assert pacer.holding is False


def test_tokens_are_released_in_blocks() -> None:
    """Four tokens wait; the fifth carries all five to the screen at once."""
    clock = FakeClock()
    pacer = PacedEmitter(block=5, now=clock)
    pacer.feed("inicio")  # consumes the first-token exemption

    for token in ("a", "b", "c", "d"):
        clock.advance(0.25)
        assert pacer.feed(token) is None
        assert pacer.holding is True

    clock.advance(0.25)
    assert pacer.feed("e") == "abcde"
    assert pacer.holding is False


def test_the_hold_ceiling_wins_over_the_block_size() -> None:
    """A stalling stream must never freeze the interface.

    Without this ceiling the buffer would wait for a token count that a model
    slowing down near the end of its context may simply never deliver - the
    exact failure the pacer exists to prevent.
    """
    clock = FakeClock()
    pacer = PacedEmitter(block=5, max_hold_s=1.2, now=clock)
    pacer.feed("inicio")

    clock.advance(0.5)
    assert pacer.feed("a") is None

    clock.advance(1.3)  # past the ceiling, with only two of five tokens
    assert pacer.feed("b") == "ab"


def test_due_flushes_a_buffer_that_stopped_receiving() -> None:
    """``feed`` only runs on arrival, so a dead stream needs a timer.

    If the model stops sending entirely, the held text would otherwise sit
    invisible until the stream closed.
    """
    clock = FakeClock()
    pacer = PacedEmitter(block=5, max_hold_s=1.2, now=clock)
    pacer.feed("inicio")
    pacer.feed("preso")

    assert pacer.due() is None  # ceiling not reached yet
    clock.advance(1.3)
    assert pacer.due() == "preso"
    assert pacer.due() is None  # nothing left to flush


def test_a_paragraph_break_flushes_immediately() -> None:
    """Structure must not lag behind prose.

    Holding text past a blank line makes a heading or list item appear after
    the paragraph that introduced it, which reads as the layout breaking.
    """
    clock = FakeClock()
    pacer = PacedEmitter(block=5, now=clock)
    pacer.feed("inicio")

    clock.advance(0.2)
    assert pacer.feed("fim do paragrafo") is None
    clock.advance(0.2)
    assert pacer.feed(".\n\n") == "fim do paragrafo.\n\n"


def test_a_fast_stream_bypasses_the_pacer() -> None:
    """Above the threshold, batching would add a stutter that was not there."""
    clock = FakeClock()
    pacer = PacedEmitter(block=5, bypass_tps=15.0, now=clock)
    pacer.feed("inicio")

    # 50 tok/s: well past the threshold once the rate window has filled.
    emitted = []
    for i in range(12):
        clock.advance(0.02)
        out = pacer.feed(f"t{i}")
        if out is not None:
            emitted.append(out)

    assert pacer.observed_tps() > 15.0
    assert "".join(emitted).endswith("t11")
    assert pacer.holding is False


def test_flush_returns_the_tail() -> None:
    """The last partial block only reaches the screen through ``flush``."""
    clock = FakeClock()
    pacer = PacedEmitter(block=5, now=clock)
    pacer.feed("inicio")
    clock.advance(0.2)
    pacer.feed("resto")

    assert pacer.flush() == "resto"
    assert pacer.flush() == ""


def test_nothing_is_lost_across_a_slow_to_fast_transition() -> None:
    """Held text must not be stranded when the pacer switches itself off.

    A stream that opens slowly and then accelerates would otherwise drop the
    tokens buffered during the slow opening.
    """
    clock = FakeClock()
    pacer = PacedEmitter(block=5, bypass_tps=15.0, now=clock)
    pacer.feed("inicio")

    clock.advance(0.3)
    pacer.feed("lento")  # held

    collected = []
    for i in range(12):
        clock.advance(0.02)
        out = pacer.feed(f"r{i}")
        if out:
            collected.append(out)

    assert "lento" in "".join(collected)
