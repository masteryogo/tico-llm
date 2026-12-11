import type { RefObject } from "react";
import { SendIcon, StopIcon } from "../icons";
import type { DocumentRecord } from "../api";
import type { UiCopy } from "../i18n";

/**
 * The input, its hint line and the send button.
 *
 * `composerRef` stays owned by the caller: focus is moved from places this
 * component knows nothing about - selecting a conversation, closing a
 * dialog - so the ref must outlive any one render of the composer.
 */
export type ComposerProps = {
  copy: UiCopy;
  composerRef: RefObject<HTMLTextAreaElement>;
  input: string;
  setInput: (next: string) => void;
  handleSend: () => void;
  /** Cuts the stream in flight; the text already received is kept. */
  handleStop: () => void;
  sending: boolean;
  useRag: boolean;
  documents: DocumentRecord[];
};

export function Composer({
  copy,
  composerRef,
  input,
  setInput,
  handleSend,
  handleStop,
  sending,
  useRag,
  documents,
}: ComposerProps) {
  return (
  <footer className="composer-wrap">
    <div className="composer-frame">
      <textarea
        ref={composerRef}
        rows={2}
        className="composer-input"
        placeholder={copy.composer.placeholder}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            handleSend();
          }
          // Esc is the reflex for "stop" and costs nothing when idle.
          if (e.key === "Escape" && sending) {
            e.preventDefault();
            handleStop();
          }
        }}
      />
      <div className="composer-bar">
        <span className="composer-hint">
          {sending
            ? copy.composer.stopHint
            : useRag && documents.length === 0
              ? copy.composer.ragEmptyHint
              : copy.composer.shortcutHint}
        </span>
        <button
          type="button"
          className={sending ? "send-btn is-stop" : "send-btn"}
          aria-label={sending ? copy.composer.stop : copy.composer.send}
          title={sending ? copy.composer.stop : copy.composer.send}
          disabled={!sending && !input.trim()}
          onClick={sending ? handleStop : handleSend}
        >
          {sending ? <StopIcon /> : <SendIcon />}
        </button>
      </div>
    </div>
  </footer>
  );
}
