import { MarkdownProse } from "../markdown";
import { CitationCard } from "./CitationCard";
import { MessageActions } from "./MessageActions";
import { formatProviderName } from "../providerName";
import type { ChatMessage } from "../api";
import type { UiCopy } from "../i18n";

/**
 * Where this answer came from: engine, model, latency, and whether a cloud
 * fallback was used.
 *
 * Provenance sits above the text, not below it, because it changes how the
 * text should be read - a local 7B and a cloud model are not the same claim,
 * and finding that out after reading is finding out too late.
 */
export function TelemetryLine({
  copy,
  message,
}: {
  copy: UiCopy;
  message: ChatMessage;
}) {
  return (
    <div className="provenance-line">
        <span className="provenance-engine">
          <span
            className={
              message.provider === "local"
                ? "engine-pip-local"
                : "engine-pip-cloud"
            }
          />
          {formatProviderName(copy, message.provider)}
        </span>
        {message.model && (
          <span className="provenance-mono">{message.model}</span>
        )}
        {message.latency_ms ? (
          <span className="provenance-mono">
            {message.latency_ms.toFixed(0)} ms
          </span>
        ) : null}
        {message.fallback_used && (
          <span className="fallback-flag">
            {copy.chat.fallback429}
          </span>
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
    return <div className="turn-user">{message.content}</div>;
  }

  return (
    <article className="turn-assistant">
          <TelemetryLine copy={copy} message={message} />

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
