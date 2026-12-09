import { strict as assert } from "node:assert";
import { test } from "node:test";
import { readFileSync } from "node:fs";

/**
 * Text contrast, checked against the palette rather than against a screenshot.
 *
 * Contrast is the one accessibility property that can be verified without
 * rendering anything, so there is no excuse for finding out from a user. The
 * threshold is WCAG AA for normal text; every pair here is text the product
 * actually draws, not a sweep of all combinations, because a ratio nobody
 * renders is a number without a reader.
 */

const AA_NORMAL = 4.5;

const CSS = readFileSync(
  new URL("../src/styles.css", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"),
  "utf8"
);

/** Read a token's value from one theme block of styles.css. */
function token(theme, name) {
  const block =
    theme === "dark"
      ? CSS.slice(CSS.indexOf(':root[data-theme="dark"]'))
      : CSS.slice(CSS.indexOf(":root {"), CSS.indexOf(':root[data-theme="dark"]'));
  const match = block.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`));
  assert.ok(match, `token --${name} not found in the ${theme} theme`);
  return match[1];
}

function luminance(hex) {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = channels.map((c) =>
    c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  );
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// Text token against the surfaces it is actually drawn on.
const PAIRS = [
  ["ink", "canvas-bg"],
  ["ink", "surface-subtle"],
  ["ink-secondary", "canvas-bg"],
  ["ink-secondary", "surface-subtle"],
  ["muted", "canvas-bg"],
  ["muted", "surface-subtle"],
  // The accent is read as text - links, active labels, the meter's figure -
  // so it answers to the same 4.5:1 as any other word on the screen. It is
  // the token most likely to be chosen by eye, which is why it is checked.
  ["accent", "canvas-bg"],
  ["accent", "surface-subtle"],
];

//: Pairs where the accent is the *background* and the label sits on top of
//: it: the primary button, the active chip. Swapping the accent for a
//: lighter hue breaks these first, and nothing else would catch it.
const ON_ACCENT = [["#ffffff", "accent-solid"]];

for (const theme of ["light", "dark"]) {
  for (const [fg, bg] of PAIRS) {
    test(`${theme}: --${fg} on --${bg} meets AA`, () => {
      const ratio = contrast(token(theme, fg), token(theme, bg));
      assert.ok(
        ratio >= AA_NORMAL,
        `${ratio.toFixed(2)}:1 is below the ${AA_NORMAL}:1 required for normal text`
      );
    });
  }
}

for (const theme of ["light", "dark"]) {
  for (const [fg, bg] of ON_ACCENT) {
    test(`${theme}: white on --${bg} meets AA`, () => {
      const ratio = contrast(fg, token(theme, bg));
      assert.ok(
        ratio >= AA_NORMAL,
        `${ratio.toFixed(2)}:1 is below the ${AA_NORMAL}:1 required for a label on a filled button`
      );
    });
  }
}
