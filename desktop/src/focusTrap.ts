/** Where Tab should jump, or null to let the browser move focus normally. */
export type WrapTarget = "first" | "last" | null;

/**
 * Decide whether Tab must wrap back inside a modal.
 *
 * `aria-modal` tells assistive technology that everything behind the dialog
 * is unreachable. Nothing in the browser enforces that, so without this rule
 * the claim is false the moment someone presses Tab on the last control: the
 * focus walks out into a page the dialog just declared inert, with no visible
 * sign of where it went.
 *
 * Only the two edges are special. Everywhere else the browser already does
 * the right thing, and intercepting would break the order a user expects.
 */
export function wrapTarget(
  activeIndex: number,
  count: number,
  shiftKey: boolean
): WrapTarget {
  // An empty dialog, or focus somewhere the query did not reach: let the
  // browser decide rather than guessing at an index that does not exist.
  if (count === 0 || activeIndex < 0) return null;

  if (shiftKey) return activeIndex === 0 ? "last" : null;
  return activeIndex === count - 1 ? "first" : null;
}
