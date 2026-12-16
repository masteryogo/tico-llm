import { MarkdownProse } from "../markdown";
import { CitationCard } from "./CitationCard";
import { MessageActions } from "./MessageActions";
import { TicoMark } from "../icons";
import { formatProviderName } from "../providerName";
import type { ChatMessage } from "../api";
import type { UiCopy } from "../i18n";

/**
 * Who is answering: the mark and the name, and nothing else.
 *
 * The model is already in the selector at the top and the latency is noise the
 * rest of the time, so neither repeats here. What does stay is what changes
 * how the text should be read: an answer that left the machine is a different
 * claim from one that did not, so a cloud engine is named beside the mark, and
 * a fallback after a 429 is flagged. The local engine needs no such label -
 * it is simply Tico.
 *
 * The mark breathes while the answer is being written, which is the one piece
 * of state this line can carry that the text itself cannot yet show.
 */
export function TelemetryLine({
  copy,
  message,
  streaming,
}: {
  copy: UiCopy;
  message: ChatMessage;
  streaming: boolean;
}) {
  const leftTheMachine = message.provider !== "local" && Boolean(message.provider);
  return (
    <div className="provenance-line">
      <span className="provenance-engine">
        <TicoMark
          className={`provenance-mark${streaming ? " provenance-mark-working" : ""}`}
        />
        Tico
      </span>
      {leftTheMachine && (
        <span className="provenance-cloud">
          {formatProviderName(copy, message.provider)}
        </span>
      )}
      {message.fallback_used && (
        <span className="fallback-flag">{copy.chat.fallback429}</span>
      )}
    </div>
  );
}

/**
 * One turn of the conversation.
 *
 * `isLast` is passed rather than derived, because only the final message can
 * be mid-stream: the cursor and the holding state belong to it alone, and a
 * component that cannot see the list cannot work that out for itself.
 */
export type MessageTurnProps = {
  copy: UiCopy;
  message: ChatMessage;
  isLast: boolean;
  sending: boolean;
  holding: boolean;
};

export function MessageTurn({
  copy,
  message,
  isLast,
  sending,
  holding,
}: MessageTurnProps) {
  if (message.role === "user") {
    return (
      <div className="turn-user">
        <div className="turn-user-bubble">{message.content}</div>
        <MessageActions copy={copy} content={message.content} />
      </div>
    );
  }

  return (
    <article className="turn-assistant">
          <TelemetryLine copy={copy} message={message} streaming={isLast && sending} />

          <MarkdownProse
            content={message.content}
            streaming={isLast && sending}
            holding={isLast && holding}
            copy={copy}
          />

          {!isLast || !sending ? (
        <MessageActions copy={copy} content={message.content} />
      ) : null}

      {message.rag_sources && message.rag_sources.length > 0 && (
        <details className="sources-disclosure">
          <summary className="sources-summary">
            {copy.chat.sourcesConsulted(message.rag_sources.length)}
          </summary>
          <div className="sources-list">
            {message.rag_sources.map((s) => (
              <CitationCard key={s.chunk_id} copy={copy} chunk={s} />
            ))}
          </div>
        </details>
      )}
        </article>
  );
}
