import type { UiCopy } from "./i18n";

/**
 * Name the engine behind an answer, in the user's language.
 *
 * A missing name is not an error: during the first frames of a stream the
 * daemon has not said which provider answered yet, so the copy says the
 * connection is still being made rather than showing an empty gap.
 */
export function formatProviderName(copy: UiCopy, raw?: string | null): string {
  if (!raw) return copy.connectingEngine;
  return copy.providersMap[raw] ?? raw;
}
