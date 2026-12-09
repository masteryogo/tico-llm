import {
  CpuIcon,
  MoonIcon,
  PanelLeftIcon,
  PlusIcon,
  ProvidersIcon,
  SunIcon,
  TrashIcon,
} from "../icons";
import { LocalFiles } from "./LocalFiles";
import type { Conversation, DocumentRecord } from "../api";
import type { Locale, UiCopy } from "../i18n";

type Tab = "chat" | "models" | "rag" | "providers";
type ThemeMode = "light" | "dark";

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
  locale: Locale;
  setLocale: (next: (prev: Locale) => Locale) => void;
  theme: ThemeMode;
  setTheme: (next: (prev: ThemeMode) => ThemeMode) => void;
  railCollapsed: boolean;
  setRailCollapsed: (next: (prev: boolean) => boolean) => void;

  tab: Tab;
  setTab: (next: Tab) => void;
  //: Sum of what is actually on the drive, not of what the catalogue offers:
  //: the footer states the cost already paid, not the cost available.
  diskUsedGb: number;
  documents: DocumentRecord[];
  useRag: boolean;
  configuredCloudCount: number;

  conversations: Conversation[];
  activeConvId: string | null;
  createNewConversation: () => void;
  selectConversation: (id: string) => void;
  removeConversation: (id: string) => void;

};

export function Sidebar({
  copy,
  locale,
  setLocale,
  theme,
  setTheme,
  railCollapsed,
  setRailCollapsed,
  tab,
  setTab,
  diskUsedGb,
  documents,
  useRag,
  configuredCloudCount,
  conversations,
  activeConvId,
  createNewConversation,
  selectConversation,
  removeConversation,
}: SidebarProps) {
  return (
    <aside className="rail" id="tico-rail">
      <div className="rail-top">
        <div className="rail-top-actions">
          <button
            type="button"
            className="theme-toggle rail-toggle"
            aria-label={railCollapsed ? copy.nav.expand : copy.nav.collapse}
            aria-expanded={!railCollapsed}
            aria-controls="tico-rail"
            title={railCollapsed ? copy.nav.expand : copy.nav.collapse}
            onClick={() => setRailCollapsed((prev) => !prev)}
          >
            <PanelLeftIcon />
          </button>
          <button
            type="button"
            className="theme-toggle"
            aria-label={
              theme === "dark" ? copy.topbar.switchToLight : copy.topbar.switchToDark
            }
            title={theme === "dark" ? copy.topbar.lightTitle : copy.topbar.darkTitle}
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
          >
            {theme === "dark" ? <SunIcon /> : <MoonIcon />}
          </button>
          <button
            type="button"
            className="theme-toggle lang-toggle"
            aria-label={copy.topbar.switchLangTitle}
            title={copy.topbar.switchLangTitle}
            onClick={() => setLocale((prev) => (prev === "pt-BR" ? "en" : "pt-BR"))}
          >
            {locale === "pt-BR" ? "EN" : "PT"}
          </button>
        </div>
      </div>

      <div className="rail-history-wrap">
        <div className="rail-section-bar">
          <span className="rail-section-title">{copy.history.title}</span>
          <button
            type="button"
            className="new-conv-btn"
            onClick={createNewConversation}
          >
            <PlusIcon />
            {copy.history.newBtn}
          </button>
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
        useRag={useRag}
        openLibrary={() => setTab("rag")}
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

        <button
          type="button"
          className={`rail-footer-row ${tab === "providers" ? "rail-footer-row-active" : ""}`}
          aria-current={tab === "providers" ? "page" : undefined}
          aria-label={tab === "providers" ? copy.nav.backToChat : copy.nav.settings}
          onClick={() => setTab(tab === "providers" ? "chat" : "providers")}
        >
          <ProvidersIcon />
          <span className="rail-footer-label">{copy.nav.settings}</span>
          <span className="rail-footer-size">{configuredCloudCount}/3</span>
        </button>
      </div>
    </aside>
  );
}
