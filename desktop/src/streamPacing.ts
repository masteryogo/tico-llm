/**
 * Paint a slow token stream in rhythmic blocks instead of token by token.
 *
 * On a machine where the model runs mostly on CPU, generation lands around four
 * tokens per second. Painting each token as it arrives puts a three-character
 * fragment on screen every 250 ms, at irregular intervals - the eye reads that
 * as stuttering, and a stuttering stream reads as a hung one.
 *
 * Holding a few tokens and painting them together does not make generation any
 * faster. It makes the cadence legible: fewer, larger, more evenly spaced
 * updates.
 *
 * The first token is never held, because it is what tells the user it worked.
 * Nothing is held longer than `maxHoldMs`, or a model that slows down near the
 * end of its context would freeze the interface waiting for a token count that
 * is not coming - the very failure this is meant to cure. A paragraph break
 * flushes immediately, so structure does not lag behind prose. Above
 * `bypassTps` the pacer disables itself, since batching a fast stream only adds
 * a stutter that was not there.
 *
 * This is a direct port of `tico_llm/cli/stream_pacing.py`; the two must stay
 * in step so the desktop app and the terminal UI read the same way.
 */

/** Tokens held before a flush. At ~4 tok/s this yields a block just over a second. */
export const DEFAULT_BLOCK = 5;

/** Never hold anything longer than this, whatever the block size says. */
export const DEFAULT_MAX_HOLD_MS = 1200;

/** Above this rate the stream is fluid on its own and the pacer steps aside. */
export const DEFAULT_BYPASS_TPS = 15;

/** Tokens used to estimate the current rate. */
const RATE_WINDOW = 8;

export interface PacedEmitterOptions {
  block?: number;
  maxHoldMs?: number;
  bypassTps?: number;
  /** Injectable clock, in milliseconds. Tests drive this by hand. */
  now?: () => number;
}

export class PacedEmitter {
  private readonly block: number;
  private readonly maxHoldMs: number;
  private readonly bypassTps: number;
  private readonly now: () => number;

  private buf: string[] = [];
  private heldSince: number | null = null;
  private arrivals: number[] = [];
  private seenFirst = false;

  constructor(options: PacedEmitterOptions = {}) {
    this.block = Math.max(1, options.block ?? DEFAULT_BLOCK);
    this.maxHoldMs = options.maxHoldMs ?? DEFAULT_MAX_HOLD_MS;
    this.bypassTps = options.bypassTps ?? DEFAULT_BYPASS_TPS;
    this.now = options.now ?? (() => performance.now());
  }

  /** Whether text is waiting to be painted - drive the `...` indicator with this. */
  get holding(): boolean {
    return this.buf.length > 0;
  }

  /** Tokens per second over the recent window, or 0 before it fills. */
  observedTps(): number {
    if (this.arrivals.length < 2) return 0;
    const spanMs = this.arrivals[this.arrivals.length - 1] - this.arrivals[0];
    if (spanMs <= 0) return 0;
    return ((this.arrivals.length - 1) / spanMs) * 1000;
  }

  /** Accept a token; return text to paint now, or null to keep waiting. */
  feed(token: string): string | null {
    if (!token) return null;

    const now = this.now();
    this.arrivals.push(now);
    if (this.arrivals.length > RATE_WINDOW) this.arrivals.shift();

    // The first token is the signal that generation started. It never waits.
    if (!this.seenFirst) {
      this.seenFirst = true;
      return token;
    }

    if (this.observedTps() >= this.bypassTps) {
      // Fast stream: emit directly, carrying out anything held during a slower
      // opening so those tokens are not stranded behind the switch.
      if (this.buf.length > 0) return this.drain() + token;
      return token;
    }

    this.buf.push(token);
    if (this.heldSince === null) this.heldSince = now;

    if (token.includes("\n\n")) return this.drain();
    if (this.buf.length >= this.block) return this.drain();
    if (now - this.heldSince >= this.maxHoldMs) return this.drain();
    return null;
  }

  /**
   * Flush if the hold ceiling has passed with no new token.
   *
   * `feed` only runs on arrival, so a stream that stalls would otherwise hold
   * its buffer indefinitely. Call this from an interval.
   */
  due(): string | null {
    if (this.buf.length === 0 || this.heldSince === null) return null;
    if (this.now() - this.heldSince >= this.maxHoldMs) return this.drain();
    return null;
  }

  /** Return everything still held. Always call this at end of stream. */
  flush(): string {
    return this.buf.length > 0 ? this.drain() : "";
  }

  private drain(): string {
    const text = this.buf.join("");
    this.buf = [];
    this.heldSince = null;
    return text;
  }
}
