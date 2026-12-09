import { strict as assert } from "node:assert";
import { test } from "node:test";
import { classifyFit } from "../.test-build/memoryFit.js";

test("weights well under the ceiling are comfortable", () => {
  assert.equal(classifyFit(4.7, 15.4), "comfortable");
});

test("weights above the ceiling are over, not merely tight", () => {
  assert.equal(classifyFit(18.0, 15.4), "over");
});

test("a plan that barely fits is tight, which is its own state", () => {
  // Fitting and being usable are different questions: weights that merely fit
  // leave nothing for the context window, and that failure arrives mid-answer.
  assert.equal(classifyFit(14.0, 15.4), "tight");
});

test("an unknown ceiling does not invent a warning", () => {
  assert.equal(classifyFit(8.0, 0), "comfortable");
});
