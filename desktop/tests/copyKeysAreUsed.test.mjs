import { strict as assert } from "node:assert";
import { test } from "node:test";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

/**
 * Every key declared in `UiCopy` must be referenced by the UI.
 *
 * An orphan key is worse than a missing one. A missing key fails to compile;
 * an orphan passes every check, including the EN/PT parity of the two tables,
 * while the screen next to it shows a sentence hardcoded in one language.
 * Five of these were found during the component extraction - consultDocs,
 * deleteAria, newBtn, activeGb, plannedGb - each with its Portuguese twin
 * written straight into the JSX beside it.
 */

/**
 * Keys that are declared without a literal reference, each for a stated
 * reason. The list is the point: an exception that has to be written down and
 * justified is a debt, while silence is a leak.
 */
const ALLOWED = new Set([
  // Looked up by the code the daemon returns - `copy.bootstrapFix[problem]` -
  // so no source file ever spells these names out.
  "runtime_not_ready",
  "binary_not_found",
  "model_not_found",
  "model_not_downloaded",
  "model_in_use",

  // Copy written for states phase D4 of the UI plan will render: the catalog
  // notes on a model card, the provider cooldown, and the retry affordance.
  // `ingestedFeedback` used to sit here too, and stayed after D4.12 started
  // using it - which is how the second test below came to exist.
  "gpuLayers",
  "estimated",
  "catalogNotes",
  "searchHeading",
  "cooldown",
  "retry",
]);

const SRC = new URL("../src/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(name) && name !== "i18n.ts" ? [path] : [];
  });
}

test("no UiCopy key is declared and never used", () => {
  const i18n = readFileSync(join(SRC, "i18n.ts"), "utf8");
  const typeBlock = i18n.slice(
    i18n.indexOf("export interface UiCopy"),
    i18n.indexOf("export const MESSAGES")
  );

  // Field names of the UiCopy interface, nested groups included.
  const declared = [...typeBlock.matchAll(/^\s{2,4}(\w+)[?]?:/gm)].map((m) => m[1]);

  const used = sourceFiles(SRC)
    .map((p) => readFileSync(p, "utf8"))
    .join("\n");

  const orphans = declared.filter(
    (key) => !ALLOWED.has(key) && !new RegExp(`\\b${key}\\b`).test(used)
  );

  assert.deepEqual(
    orphans,
    [],
    `chaves declaradas e nunca usadas: ${orphans.join(", ")}`
  );
});

test("no exception in ALLOWED is stale", () => {
  // An allowlist that only ever grows stops being a list of known exceptions
  // and becomes a list of things nobody checked. Each entry here claims a key
  // cannot be found by this scan; once the key IS found, the claim is false
  // and the entry has to go, or the next orphan hides behind it.
  const i18n = readFileSync(join(SRC, "i18n.ts"), "utf8");
  const typeBlock = i18n.slice(
    i18n.indexOf("export interface UiCopy"),
    i18n.indexOf("export const MESSAGES")
  );
  const declared = new Set(
    [...typeBlock.matchAll(/^\s{2,4}(\w+)[?]?:/gm)].map((m) => m[1])
  );

  const used = sourceFiles(SRC)
    .map((p) => readFileSync(p, "utf8"))
    .join("\n");

  const stale = [...ALLOWED].filter(
    (key) => declared.has(key) && new RegExp(`\\b${key}\\b`).test(used)
  );

  assert.deepEqual(
    stale,
    [],
    `exceções que já não são necessárias: ${stale.join(", ")}`
  );
});
