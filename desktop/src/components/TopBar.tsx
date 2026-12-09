import { BookSearchIcon } from "../icons";
import ticoLogo from "../assets/tico-logo.png";
import type { CatalogItem, DocumentRecord, RoutingMode } from "../api";
import type { UiCopy } from "../i18n";
import { VramChip } from "./VramChip";
import { ModelSelector } from "./ModelSelector";
import { RouteBadge } from "./RouteBadge";

/**
 * The bar above the conversation: where the answer will come from, and
 * whether the user's documents are consulted.
 *
 * Both controls change the meaning of the next answer rather than its
 * appearance, which is why they sit above the thread instead of inside the
 * composer - a setting that rewrites the result should not look like
 * formatting.
 *
 * The memory reading sits here for the same reason, and because the approved
 * plan put it here: it was built into the sidebar by mistake, where a number
 * that decides whether the machine survives the next load competed with the
 * conversation list for attention.
 */
export type TopBarProps = {
  copy: UiCopy;
  mode: RoutingMode;
  changeMode: (next: RoutingMode) => void;
  useRag: boolean;
  setUseRag: (next: (prev: boolean) => boolean) => void;
  documents: DocumentRecord[];

  localReady: boolean;
  activeRssGb: number;
  plannedRamGb: number;
  safeCeiling: number;
  //: False until the daemon's first answer arrives, which is not the same as
  //: a daemon reporting zero.
  hasReading: boolean;

  chatCatalog: CatalogItem[];
  activeLocalModel: string | null | undefined;
  recommendedId: string | null;
  busyLocal: boolean;
  toggleLocalRuntime: (modelId?: string) => void;
};

export function TopBar({
  copy,
  mode,
  changeMode,
  useRag,
  setUseRag,
  documents,
  localReady,
  activeRssGb,
  plannedRamGb,
  safeCeiling,
  hasReading,
  chatCatalog,
  activeLocalModel,
  recommendedId,
  busyLocal,
  toggleLocalRuntime,
}: TopBarProps) {
  return (
    <header className="instrument-bar">
      {/* The mark sits with the model name, not above the conversation list:
          together they answer "what am I talking to", which is one question
          and belongs in one place - so they are one group, not two children
          that `space-between` would push to opposite ends of the bar. */}
      <div className="instrument-left">
        {/* The mark alone stopped working when it shrank to fit the bar: it
            is 88x60 pixel art, and the inner square - the only shape that
            makes it read as something rather than a blob - disappears below
            about 40px. The reference solves this by setting the name in type
            beside the icon, which is also what gives the product a word a
            screen reader and a user can both say. */}
        <h1 className="brand-mark">
          <img className="brand-logo" src={ticoLogo} alt="" aria-hidden="true" />
          <span className="brand-word">Tico</span>
        </h1>

        <ModelSelector
          copy={copy}
          catalog={chatCatalog}
          activeModelId={activeLocalModel}
          recommendedId={recommendedId}
          localReady={localReady}
          busy={busyLocal}
          onPick={toggleLocalRuntime}
        />
      </div>

      <div className="instrument-right">
        <RouteBadge copy={copy} mode={mode} changeMode={changeMode} />

        <VramChip
          copy={copy}
          localReady={localReady}
          activeRssGb={activeRssGb}
          plannedRamGb={plannedRamGb}
          safeCeiling={safeCeiling}
          hasReading={hasReading}
        />

        <button
        type="button"
        role="switch"
        aria-checked={useRag}
        className="doc-switch"
        onClick={() => setUseRag((v) => !v)}
      >
        <span className="doc-switch-icon">
          <BookSearchIcon />
        </span>
        <span>{copy.topbar.consultDocs(documents.length)}</span>
        <span className={`switch-track ${useRag ? "switch-track-on" : ""}`}>
          <span className="switch-thumb" />
        </span>
        </button>
      </div>
    </header>
  );
}
