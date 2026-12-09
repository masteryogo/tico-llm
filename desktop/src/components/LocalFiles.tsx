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
 */
export type LocalFilesProps = {
  copy: UiCopy;
  documents: DocumentRecord[];
  useRag: boolean;
  openLibrary: () => void;
};

export function LocalFiles({
  copy,
  documents,
  useRag,
  openLibrary,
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

          <p
            className={`rail-files-state ${useRag ? "rail-files-state-on" : ""}`}
          >
            {useRag ? copy.context.consulted : copy.context.indexedOnly}
          </p>
        </>
      )}
    </div>
  );
}
