import { DocsIcon } from "../icons";
import type { DocumentRecord } from "../api";
import type { UiCopy } from "../i18n";
import { summarizeContext } from "../contextSummary";

/** How many files are listed before the section defers to its own screen. */
const LISTED = 4;

/**
 * The documents on this machine, named rather than counted.
 *
 * The label this replaces read `Arquivos locais · 2 ativos`, which the design
 * review called the worst line on the screen: "active" could mean on disk,
 * in the index, or being read by the next answer, and in a product whose
 * claim is answering about *your* files, that ambiguity decides whether the
 * answer can be trusted.
 *
 * So the section states one fact only - these are indexed - and defers the
 * second question to the context line above the composer, which is where it
 * can be answered for a specific reply. Two places, two different questions,
 * neither of them guessing.
 *
 * `documents` holds what the user ingested, never docset pages: those are a
 * different corpus read by a different tool (`search_docs` against DevDocs,
 * not `rag_search` against these), and listing them together taught the
 * reader that one search covered both. They are named by count instead, which
 * says they exist without pretending they are the same thing.
 */
export type LocalFilesProps = {
  copy: UiCopy;
  documents: DocumentRecord[];
  docsetCount: number;
  useRag: boolean;
  openLibrary: () => void;
  /** Two corpora, two screens: this one opens the DevDocs library. */
  openDocsets: () => void;
};

export function LocalFiles({
  copy,
  documents,
  docsetCount,
  useRag,
  openLibrary,
  openDocsets,
}: LocalFilesProps) {
  const { named, extra } = summarizeContext(
    documents.map((d) => d.title),
    LISTED
  );
  const listed = documents.slice(0, named.length);

  return (
    <div className="rail-files">
      <div className="rail-section-bar">
        <span className="rail-section-title">{copy.files.title}</span>
        <button type="button" className="rail-files-manage" onClick={openLibrary}>
          {copy.files.manage}
        </button>
      </div>

      {documents.length === 0 ? (
        <p className="rail-files-empty">{copy.files.empty}</p>
      ) : (
        <>
          <ul className="rail-files-list">
            {listed.map((doc) => (
              <li key={doc.id} className="rail-file-chip" title={doc.source}>
                <DocsIcon />
                <span className="rail-file-name">{doc.title}</span>
              </li>
            ))}
          </ul>

          {extra > 0 && (
            <button type="button" className="rail-files-more" onClick={openLibrary}>
              {copy.context.andMore(extra)}
            </button>
          )}

          {/* Only while the documents are actually being consulted. With
              search off there is nothing to report here: the section already
              says these files are indexed, and a second line restating it in
              other words was noise. */}
          {useRag && (
            <p className="rail-files-state rail-files-state-on">
              {copy.context.consulted}
            </p>
          )}
        </>
      )}

      {/* Outside the branch above on purpose. Docsets are indexed whether or
          not the user ingested anything of their own, and showing "nothing
          indexed yet" beside a thousand indexed DevDocs pages would be the
          one thing this section must never do: misreport the index.

          It opens the DevDocs library, not this section's own screen: a row
          that counts one corpus and then opens another is a lie told by a
          click. */}
      {docsetCount > 0 && (
        <button type="button" className="rail-files-more" onClick={openDocsets}>
          {copy.files.docsets(docsetCount)}
        </button>
      )}
    </div>
  );
}
