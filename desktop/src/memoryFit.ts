/** How comfortably a memory plan fits the machine. */
export type MemoryFit = "comfortable" | "tight" | "over";

/** Share of the safe ceiling above which a plan stops being comfortable. */
const TIGHT_FRACTION = 0.85;

/**
 * Classify a memory plan against the budget this machine can safely give it.
 *
 * Fitting and being usable are different questions. Weights that merely fit
 * leave nothing for the context window to grow into, and the failure that
 * follows arrives mid-answer rather than at load time - which is why `tight`
 * exists as a state of its own instead of being rounded down to `over` or up
 * to `comfortable`.
 *
 * A ceiling of zero means the daemon has not reported hardware yet. That is
 * an absence of knowledge, not a verdict, so it does not raise a warning.
 */
export function classifyFit(usedGb: number, safeCeilingGb: number): MemoryFit {
  if (safeCeilingGb <= 0) return "comfortable";
  if (usedGb > safeCeilingGb) return "over";
  if (usedGb > safeCeilingGb * TIGHT_FRACTION) return "tight";
  return "comfortable";
}
