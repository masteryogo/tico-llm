import test from "node:test";
import assert from "node:assert/strict";

const { splitDocsets, docsetOf, isDevDocsSource } = await import(
  "../.test-build/docsetGroups.js"
);

test("a user's own documents are kept, in order", () => {
  const split = splitDocsets([
    { source: "file:/a.md" },
    { source: "devdocs:node~24_lts:fs" },
    { source: "note:plan" },
  ]);
  assert.deepEqual(split.own.map((d) => d.source), ["file:/a.md", "note:plan"]);
});

test("docset pages are counted, not listed", () => {
  const split = splitDocsets([
    { source: "devdocs:node~24_lts:fs" },
    { source: "devdocs:node~24_lts:url" },
    { source: "devdocs:python~3.13:re" },
  ]);
  assert.equal(split.own.length, 0);
  assert.equal(split.docsetPages, 3);
  assert.equal(split.docsetCount, 2, "two distinct docsets");
});

test("an empty list reports zeroes, not NaN", () => {
  const split = splitDocsets([]);
  assert.deepEqual(split, { own: [], docsetPages: 0, docsetCount: 0 });
});

test("the slug stops at the path separator", () => {
  assert.equal(docsetOf("devdocs:node~24_lts:worker_threads"), "node~24_lts");
  // A path containing a colon must not extend the slug.
  assert.equal(docsetOf("devdocs:rust:std:vec"), "rust");
  assert.equal(docsetOf("file:/notes.md"), null);
});

test("a source that merely mentions devdocs is not one", () => {
  assert.equal(isDevDocsSource("file:/my-devdocs:notes.md"), false);
});
