import { useState } from "react";
import type { RetrievedChunk } from "../api";
import type { UiCopy } from "../i18n";

/** How many characters of an excerpt are shown before it is cut. */
const EXCERPT_CHARS = 260;

/**
 * One retrieved passage, shown as evidence for the answer above it.
 *
 * This is the element that justifies local RAG at all: an answer about the
 * user's own documents is worth no more than its ability to say where it came
 * from. So the card leads with the document and the passage number, and the
 * verbatim text sits directly below - close enough to check without leaving
 * the conversation.
 *
 * The retrieval method and score are shown but recede. They matter when an
 * answer looks wrong and the user wants to know whether the passage was found
 * by keyword or by meaning; they are noise the rest of the time.
 */
export function CitationCard({
  copy,
  chunk,
}: {
  copy: UiCopy;
  chunk: RetrievedChunk;
}) {
  const [copied, setCopied] = useState(false);

  // Copying the path is the affordance that costs nothing: opening the file
  // would mean adding a Tauri opener plugin, and a dependency is not a
  // decision this component gets to make on its own.
  const copyPath = async () => {
    try {
      await navigator.clipboard.writeText(chunk.source);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // A clipboard the browser refuses is not worth an error dialog: the
      // path is already on screen in the title attribute.
    }
  };

  const excerpt =
    chunk.content.length > EXCERPT_CHARS
      ? `${chunk.content.slice(0, EXCERPT_CHARS)}…`
      : chunk.content;

  return (
    <article className="citation-card">
      <header className="citation-head">
        <button
          type="button"
          className="citation-source"
          title={chunk.source}
          onClick={copyPath}
        >
          <span className="citation-title">{chunk.title}</span>
          <span className="citation-locator">
            {copy.chat.excerpt(chunk.chunk_index + 1)}
          </span>
        </button>
        <span className="citation-method">
          {chunk.method === "hybrid" ? copy.chat.hybridMethod : copy.chat.bm25Method}{" "}
          ({chunk.score})
        </span>
      </header>

      <blockquote className="citation-excerpt">{excerpt}</blockquote>

      {copied && <span className="citation-copied">{copy.chat.copied}</span>}
    </article>
  );
}
