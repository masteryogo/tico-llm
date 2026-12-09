import { DocsIcon } from "../icons";
import type { DocumentRecord } from "../api";
import type { UiCopy } from "../i18n";
import { summarizeContext } from "../contextSummary";

/**
 * What the next answer will actually be able to read.
 *
 * The label this replaces said "local files · 2 active", which left the
 * reader to guess between three different things: files on disk, files in the
 * index, and files this answer will consult. In a product whose whole claim is
 * answering about *your* documents, that ambiguity is not cosmetic - it
 * decides whether the user trusts the answer.
 *
 * So the panel states the two facts separately. How many documents are
 * indexed is a property of the library; whether they are consulted is a
 * property of this conversation, and the second can be false while the first
 * is large.
 */
export function ContextPanel({
  copy,
  documents,
  useRag,
}: {
  copy: UiCopy;
  documents: DocumentRecord[];
  useRag: boolean;
}) {
  if (documents.length === 0) return null;

  const { named, extra } = summarizeContext(documents.map((d) => d.title));

  return (
    <div
      className={`context-panel ${useRag ? "context-panel-on" : "context-panel-off"}`}
    >
      <span className="context-state">
        <DocsIcon />
        {useRag ? copy.context.consulted : copy.context.indexedOnly}
      </span>
      <span className="context-names">
        {named.join(" · ")}
        {extra > 0 && ` ${copy.context.andMore(extra)}`}
      </span>
    </div>
  );
}
