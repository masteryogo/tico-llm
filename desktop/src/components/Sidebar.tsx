import {
  BookSearchIcon,
  CpuIcon,
  PanelLeftIcon,
  PlusIcon,
  ProvidersIcon,
  TrashIcon,
} from "../icons";
import { LocalFiles } from "./LocalFiles";
import type { Conversation, DocumentRecord } from "../api";
import type { UiCopy } from "../i18n";
import type { Tab } from "../tabs";


/**
 * Props of the left rail.
 *
 * There are many, and the number is the point: lifted verbatim out of a
 * 1296-line `App()`, the list shows the rail doing four separate jobs -
 * branding and chrome, navigation, conversation history, and the memory
 * meter. Splitting them is the next step; moving them unchanged is this one,
 * so that any visual regression here is a copy error and nothing else.
 */
export type SidebarProps = {
  copy: UiCopy;
  railCollapsed: boolean;
  setRailCollapsed: (next: (prev: boolean) => boolean) => void;

  tab: Tab;
  setTab: (next: Tab) => void;
  //: Sum of what is actually on the drive, not of what the catalogue offers:
  //: the footer states the cost already paid, not the cost available.
  diskUsedGb: number;
  documents: DocumentRecord[];
  /** How many DevDocs sets are indexed, named here but listed on their page. */
  docsetCount: number;
  useRag: boolean;
  configuredCloudCount: number;
  openSettings: () => void;

  conversations: Conversation[];
  activeConvId: string | null;
  createNewConversation: () => void;
  selectConversation: (id: string) => void;
  removeConversation: (id: string) => void;
  removeAllConversations: () => void;

};

export function Sidebar({
  copy,
  railCollapsed,
  setRailCollapsed,
  tab,
  setTab,
  diskUsedGb,
  documents,
  docsetCount,
  useRag,
  configuredCloudCount,
  openSettings,
  conversations,
  activeConvId,
  createNewConversation,
  selectConversation,
  removeConversation,
  removeAllConversations,
}: SidebarProps) {
  return (
    <aside className="rail" id="tico-rail">
      <div className="rail-top">
        <div className="rail-top-actions">
          <button
            type="button"
            className="icon-btn rail-toggle"
            aria-label={railCollapsed ? copy.nav.expand : copy.nav.collapse}
            aria-expanded={!railCollapsed}
            aria-controls="tico-rail"
            title={railCollapsed ? copy.nav.expand : copy.nav.collapse}
            onClick={() => setRailCollapsed((prev) => !prev)}
          >
            <PanelLeftIcon />
          </button>
        </div>
      </div>

      <div className="rail-history-wrap">
        <div className="rail-section-bar">
          <span className="rail-section-title">{copy.history.title}</span>
          <div className="rail-section-actions">
            {conversations.length > 0 && (
              <button
                type="button"
                className="clear-conv-btn"
                aria-label={copy.history.deleteAllAria}
                title={copy.history.deleteAllTitle}
                onClick={removeAllConversations}
              >
                <TrashIcon />
              </button>
            )}
            <button
              type="button"
              className="new-conv-btn"
              onClick={createNewConversation}
            >
              <PlusIcon />
              {copy.history.newBtn}
            </button>
          </div>
        </div>

        <div className="history-list">
          {conversations.length === 0 && (
            <div className="history-empty">{copy.history.empty}</div>
          )}
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`history-row ${activeConvId === c.id ? "history-row-active" : ""}`}
            >
              <button
                type="button"
                className="history-select"
                onClick={() => selectConversation(c.id)}
              >
                {c.title}
              </button>
              <button
                type="button"
                className="history-delete"
                aria-label={copy.history.deleteAria(c.title)}
                title={copy.history.deleteTitle}
                onClick={() => removeConversation(c.id)}
              >
                <TrashIcon />
              </button>
            </div>
          ))}
        </div>
      </div>

      <LocalFiles
        copy={copy}
        documents={documents}
        docsetCount={docsetCount}
        useRag={useRag}
        openLibrary={() => setTab("rag")}
        openDocsets={() => setTab("docs")}
      />

      {/* The destinations the four tabs used to hold, demoted to a footer.

          Nothing became unreachable: the conversation is the screen, the
          documents live in their own section above, and these two are the
          places a user visits to set something up and then leaves. A row
          that is opened once a week does not earn a permanent slot at eye
          level, which is what the tab strip was giving it. */}
      <div className="rail-footer">
        <button
          type="button"
          className={`rail-footer-row ${tab === "models" ? "rail-footer-row-active" : ""}`}
          aria-current={tab === "models" ? "page" : undefined}
          aria-label={tab === "models" ? copy.nav.backToChat : copy.nav.modelsOnDisk}
          onClick={() => setTab(tab === "models" ? "chat" : "models")}
        >
          <CpuIcon />
          <span className="rail-footer-label">{copy.nav.modelsOnDisk}</span>
          <span className="rail-footer-size">
            {copy.nav.diskSize(diskUsedGb.toFixed(1))}
          </span>
        </button>

        {/* The library needs a row of its own, not only the count above it:
            that count is hidden while nothing is installed, which is exactly
            when someone needs to reach this page to install the first set. */}
        <button
          type="button"
          className={`rail-footer-row ${tab === "docs" ? "rail-footer-row-active" : ""}`}
          aria-current={tab === "docs" ? "page" : undefined}
          aria-label={tab === "docs" ? copy.nav.backToChat : copy.nav.referenceDocs}
          onClick={() => setTab(tab === "docs" ? "chat" : "docs")}
        >
          <BookSearchIcon />
          <span className="rail-footer-label">{copy.nav.referenceDocs}</span>
          <span className="rail-footer-size">
            {copy.nav.docsetCount(docsetCount)}
          </span>
        </button>

        <button
          type="button"
          className="rail-footer-row"
          aria-haspopup="dialog"
          aria-label={copy.nav.settings}
          onClick={(e) => {
            // The dialog returns focus to whatever was focused when it
            // opened, and a button is not reliably focused by its own click:
            // Safari leaves focus on the body, and so does a programmatic
            // click. Claiming it here makes the restore land.
            e.currentTarget.focus();
            openSettings();
          }}
        >
          <ProvidersIcon />
          <span className="rail-footer-label">{copy.nav.settings}</span>
          <span className="rail-footer-size">{configuredCloudCount}/3</span>
        </button>
      </div>
    </aside>
  );
}
