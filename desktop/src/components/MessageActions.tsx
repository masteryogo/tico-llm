import { useState } from "react";
import { CopyIcon } from "../icons";
import type { UiCopy } from "../i18n";

/** How long the "copied" confirmation stays on screen. */
const CONFIRM_MS = 1600;

/**
 * Actions that belong to a finished answer.
 *
 * They are revealed on hover rather than drawn permanently, because the
 * previous layout gave three different kinds of thing the same visual weight:
 * actions the user can take, telemetry about how the answer was produced, and
 * suggestions about what to ask next. Reading the line meant sorting them out
 * every time. Hover separates what you do from what you read.
 *
 * Nothing is hidden that the keyboard cannot reach: the row stays in the
 * accessibility tree and becomes visible on focus, so hover is a visual
 * economy and not a gate.
 */
export function MessageActions({
  copy,
  content,
}: {
  copy: UiCopy;
  content: string;
}) {
  const [copied, setCopied] = useState(false);

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), CONFIRM_MS);
    } catch {
      // A refused clipboard is not worth interrupting the conversation for;
      // the text is on screen and selectable.
    }
  };

  return (
    <div className="message-actions">
      <button
        type="button"
        className="message-action"
        title={copied ? copy.chat.copied : copy.chat.copy}
        aria-label={copied ? copy.chat.copied : copy.chat.copy}
        onClick={onCopy}
      >
        <CopyIcon />
        <span>{copied ? copy.chat.copied : copy.chat.copy}</span>
      </button>
    </div>
  );
}
