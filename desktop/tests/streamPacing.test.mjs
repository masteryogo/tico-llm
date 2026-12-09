/**
 * Timing rules of the paced token emitter, mirroring tests/test_stream_pacing.py.
 *
 * The two implementations must behave identically, or the desktop app and the
 * terminal UI would read differently from the same stream. Each case here has a
 * counterpart in the Python suite, and the clock is injected in both, so the
 * ceilings are verified exactly rather than by sleeping through them.
 *
 * Written in JavaScript against Node's built-in test runner so that verifying a
 * presentation detail costs the project no new dependency. `npm test` compiles
 * streamPacing.ts first; nothing else in src/ is built.
 */

import test from "node:test";
import assert from "node:assert/strict";

import { PacedEmitter } from "../.test-build/streamPacing.js";

/** A clock the test moves by hand, in milliseconds. */
function fakeClock() {
  const state = { t: 0 };
  const now = () => state.t;
  now.advance = (ms) => {
    state.t += ms;
  };
  return now;
}

test("the first token is never held", () => {
  // The first token is what tells the user generation started. Delaying it to
  // fill a buffer trades the most informative moment of the stream for cadence
  // the user cannot yet perceive, with nothing on screen to compare against.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, now });

  assert.equal(pacer.feed("Ola"), "Ola");
  assert.equal(pacer.holding, false);
});

test("tokens are released in blocks", () => {
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, now });
  pacer.feed("inicio"); // consumes the first-token exemption

  for (const token of ["a", "b", "c", "d"]) {
    now.advance(250);
    assert.equal(pacer.feed(token), null);
    assert.equal(pacer.holding, true);
  }

  now.advance(250);
  assert.equal(pacer.feed("e"), "abcde");
  assert.equal(pacer.holding, false);
});

test("the hold ceiling wins over the block size", () => {
  // Without this ceiling the buffer would wait for a token count that a model
  // slowing down near the end of its context may never deliver - the exact
  // failure the pacer exists to prevent.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, maxHoldMs: 1200, now });
  pacer.feed("inicio");

  now.advance(500);
  assert.equal(pacer.feed("a"), null);

  now.advance(1300); // past the ceiling, with only two of five tokens
  assert.equal(pacer.feed("b"), "ab");
});

test("due() flushes a buffer that stopped receiving", () => {
  // feed() only runs on arrival, so a stream that goes quiet would leave its
  // last block invisible until the connection closed.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, maxHoldMs: 1200, now });
  pacer.feed("inicio");
  pacer.feed("preso");

  assert.equal(pacer.due(), null); // ceiling not reached yet
  now.advance(1300);
  assert.equal(pacer.due(), "preso");
  assert.equal(pacer.due(), null); // nothing left to flush
});

test("a paragraph break flushes immediately", () => {
  // Holding text past a blank line makes a heading or list item appear after
  // the paragraph that introduced it, which reads as the layout breaking.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, now });
  pacer.feed("inicio");

  now.advance(200);
  assert.equal(pacer.feed("fim do paragrafo"), null);
  now.advance(200);
  assert.equal(pacer.feed(".\n\n"), "fim do paragrafo.\n\n");
});

test("a fast stream bypasses the pacer", () => {
  // Above the threshold, batching would add a stutter that was not there.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, bypassTps: 15, now });
  pacer.feed("inicio");

  const emitted = [];
  for (let i = 0; i < 12; i++) {
    now.advance(20); // 50 tok/s
    const out = pacer.feed(`t${i}`);
    if (out !== null) emitted.push(out);
  }

  assert.ok(pacer.observedTps() > 15);
  assert.ok(emitted.join("").endsWith("t11"));
  assert.equal(pacer.holding, false);
});

test("flush returns the tail", () => {
  // The last partial block only reaches the screen through flush().
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, now });
  pacer.feed("inicio");
  now.advance(200);
  pacer.feed("resto");

  assert.equal(pacer.flush(), "resto");
  assert.equal(pacer.flush(), "");
});

test("nothing is lost across a slow-to-fast transition", () => {
  // A stream that opens slowly and then accelerates would otherwise drop the
  // tokens buffered during the slow opening.
  const now = fakeClock();
  const pacer = new PacedEmitter({ block: 5, bypassTps: 15, now });
  pacer.feed("inicio");

  now.advance(300);
  pacer.feed("lento"); // held

  const collected = [];
  for (let i = 0; i < 12; i++) {
    now.advance(20);
    const out = pacer.feed(`r${i}`);
    if (out) collected.push(out);
  }

  assert.ok(collected.join("").includes("lento"));
});
