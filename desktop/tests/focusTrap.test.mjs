import { strict as assert } from "node:assert";
import { test } from "node:test";
import { wrapTarget } from "../.test-build/focusTrap.js";

test("Tab on the last control returns to the first", () => {
  assert.equal(wrapTarget(4, 5, false), "first");
});

test("Shift+Tab on the first control returns to the last", () => {
  assert.equal(wrapTarget(0, 5, true), "last");
});

test("the browser keeps the middle of the order to itself", () => {
  // Intercepting here would reorder a sequence the user already knows.
  assert.equal(wrapTarget(2, 5, false), null);
  assert.equal(wrapTarget(2, 5, true), null);
});

test("the first control going forward is not an edge", () => {
  assert.equal(wrapTarget(0, 5, false), null);
});

test("the last control going backward is not an edge", () => {
  assert.equal(wrapTarget(4, 5, true), null);
});

test("a single control wraps to itself in both directions", () => {
  assert.equal(wrapTarget(0, 1, false), "first");
  assert.equal(wrapTarget(0, 1, true), "last");
});

test("focus outside the query does not get moved", () => {
  // -1 is what indexOf returns when the focused node is not in the list;
  // treating it as an edge would yank focus on an ordinary Tab.
  assert.equal(wrapTarget(-1, 5, false), null);
  assert.equal(wrapTarget(0, 0, false), null);
});
