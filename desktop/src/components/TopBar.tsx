import { TicoMark } from "../icons";
import type { CatalogItem } from "../api";
import type { UiCopy } from "../i18n";
import { ModelSelector } from "./ModelSelector";

/**
 * The bar above the conversation: what the user is talking to, and nothing
 * else.
 *
 * It used to carry three more controls - the routing mode, the memory
 * reading and the retrieval switch. Those moved into Settings: two of them
 * are chosen once and then left alone for weeks, and the third is a number
 * that only matters when a local model is being loaded. Charging every
 * conversation a permanent strip of the window for them bought nothing, and
 * it crowded the one thing the bar has to answer at a glance - which model
 * is about to reply.
 *
 * What stays is the mark and the model name, which answer that question
 * together, which is why they are one group rather than two children that
 * `space-between` would push to opposite ends.
 */
export type TopBarProps = {
  copy: UiCopy;
  localReady: boolean;
  chatCatalog: CatalogItem[];
  activeLocalModel: string | null | undefined;
  recommendedId: string | null;
  busyLocal: boolean;
  toggleLocalRuntime: (modelId?: string) => void;
};

export function TopBar({
  copy,
  localReady,
  chatCatalog,
  activeLocalModel,
  recommendedId,
  busyLocal,
  toggleLocalRuntime,
}: TopBarProps) {
  return (
    <header className="instrument-bar">
      <div className="instrument-left">
        {/* The mark alone stopped working when it shrank to fit the bar: it
            is 88x60 pixel art, and the inner square - the only shape that
            makes it read as something rather than a blob - disappears below
            about 40px. The reference solves this by setting the name in type
            beside the icon, which is also what gives the product a word a
            screen reader and a user can both say. */}
        <h1 className="brand-mark">
          <TicoMark className="brand-logo" />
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
    </header>
  );
}
