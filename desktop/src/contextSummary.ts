/** How many documents the context line names before counting the rest. */
export const NAMED_LIMIT = 3;

/** What the context line says, split from how it is drawn. */
export type ContextSummary = {
  named: string[];
  extra: number;
};

/**
 * Choose which documents to name in the context line.
 *
 * Naming every document turns a one-line reassurance into a wall that pushes
 * the composer down the screen, and naming none returns to the ambiguity this
 * panel exists to remove. A few names plus a count keeps the common case
 * legible and the large case honest.
 *
 * `limit` exists because the rail and the context line have different room,
 * not different rules: the rail is a column with a footer under it, the
 * context line is one row above the composer. Same decision, two budgets.
 */
export function summarizeContext(
  titles: string[],
  limit: number = NAMED_LIMIT
): ContextSummary {
  const named = titles.slice(0, limit);
  return { named, extra: titles.length - named.length };
}
