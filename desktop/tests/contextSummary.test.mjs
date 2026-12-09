import { strict as assert } from "node:assert";
import { test } from "node:test";
import { summarizeContext } from "../.test-build/contextSummary.js";

test("a short list is named in full, with nothing left over", () => {
  const { named, extra } = summarizeContext(["Contrato.pdf", "Notas.md"]);
  assert.deepEqual(named, ["Contrato.pdf", "Notas.md"]);
  assert.equal(extra, 0);
});

test("a long list names three and counts the rest", () => {
  // Naming every document pushes the composer down the screen; naming none
  // restores the ambiguity this panel exists to remove.
  const { named, extra } = summarizeContext(["a", "b", "c", "d", "e"]);
  assert.deepEqual(named, ["a", "b", "c"]);
  assert.equal(extra, 2);
});

test("an empty library is not reported as a negative remainder", () => {
  assert.deepEqual(summarizeContext([]), { named: [], extra: 0 });
});

test("the rail may name more than the context line without changing the rule", () => {
  // Same decision, two budgets: a column with a footer under it has room the
  // single line above the composer does not.
  const titles = ["a", "b", "c", "d", "e"];
  assert.deepEqual(summarizeContext(titles, 4), {
    named: ["a", "b", "c", "d"],
    extra: 1,
  });
});

test("a limit past the end still reports no remainder", () => {
  assert.equal(summarizeContext(["a", "b"], 4).extra, 0);
});
