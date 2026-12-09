/**
 * Reading the daemon's error replies.
 *
 * The daemon answers failures with `{"detail": {"code", "message"}}`. The code
 * is what the interface translates; the message is English by design. Before
 * this parsing existed the raw message was shown, which put an English
 * sentence inside a Portuguese panel.
 */

import test from "node:test";
import assert from "node:assert/strict";

import { DaemonError, daemonError } from "../.test-build/daemonError.js";

/** A Response-like object; only text() and status are read. */
function reply(body, status = 500) {
  return {
    status,
    text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
  };
}

test("extracts the code and message from a structured detail", async () => {
  const err = await daemonError(
    reply({ detail: { code: "model_not_downloaded", message: "not on disk" } }, 409),
  );

  assert.ok(err instanceof DaemonError);
  assert.equal(err.code, "model_not_downloaded");
  assert.equal(err.message, "not on disk");
});

test("a plain-string detail still yields a usable error", async () => {
  // FastAPI's own validation errors, and any older daemon, send a string.
  const err = await daemonError(reply({ detail: "field required" }, 422));

  assert.equal(err.code, "tico_error");
  assert.equal(err.message, "field required");
});

test("a non-JSON body is passed through rather than swallowed", async () => {
  // A proxy or captive portal can answer with HTML; hiding it would leave the
  // user with no clue at all.
  const err = await daemonError(reply("<html>502 Bad Gateway</html>", 502));

  assert.equal(err.code, "tico_error");
  assert.match(err.message, /Bad Gateway/);
});

test("an empty body falls back to the status code", async () => {
  const err = await daemonError(reply("", 503));

  assert.equal(err.code, "tico_error");
  assert.match(err.message, /503/);
});

test("a detail without a code is not mistaken for one", async () => {
  const err = await daemonError(reply({ detail: { message: "no code here" } }, 500));

  assert.equal(err.code, "tico_error");
});
