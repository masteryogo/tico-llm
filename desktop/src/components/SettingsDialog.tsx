import { useEffect, useState } from "react";
import { KeyIcon, MoonIcon, SunIcon } from "../icons";
import { api } from "../api";
import type { DaemonStatus, ToolInfo, ToolsListing } from "../api";
import type { Locale, UiCopy } from "../i18n";
import { formatProviderName } from "../providerName";
import { Dialog } from "./Dialog";

type ThemeMode = "light" | "dark";

type KeyProvider = "groq" | "gemini" | "openrouter";

/**
 * Everything the user sets once and then forgets, in one dialog.
 *
 * It used to be a full screen reached from the rail, which made configuring a
 * cloud key a navigation away from the conversation - and theme and language
 * sat somewhere else entirely, as two unlabelled icons in the rail's top
 * corner. Icons with no word beside them are a guessing game, and the guess
 * is made by the people least able to afford it.
 *
 * A dialog is the right shape because nothing here is read alongside the
 * conversation: you open it, change one thing, and leave.
 */
export type SettingsDialogProps = {
  copy: UiCopy;
  open: boolean;
  onClose: () => void;

  theme: ThemeMode;
  setTheme: (next: (prev: ThemeMode) => ThemeMode) => void;
  locale: Locale;
  setLocale: (next: (prev: Locale) => Locale) => void;

  status: DaemonStatus | null;
  geminiKey: string;
  setGeminiKey: (next: string) => void;
  groqKey: string;
  setGroqKey: (next: string) => void;
  openrouterKey: string;
  setOpenrouterKey: (next: string) => void;
  handleSaveKeys: () => Promise<boolean>;
  keysFeedback: string | null;

  toolsEnabled: boolean;
  onToggleTools: (next: boolean) => void;
};

export function SettingsDialog({
  copy,
  open,
  onClose,
  theme,
  setTheme,
  locale,
  setLocale,
  status,
  geminiKey,
  setGeminiKey,
  groqKey,
  setGroqKey,
  openrouterKey,
  setOpenrouterKey,
  handleSaveKeys,
  keysFeedback,
  toolsEnabled,
  onToggleTools,
}: SettingsDialogProps) {
  const [keyTarget, setKeyTarget] = useState<KeyProvider | null>(null);
  const [toolsListing, setToolsListing] = useState<ToolsListing | null>(null);
  const [toolsFailed, setToolsFailed] = useState(false);

  // The list is the daemon's, not a copy kept here: it is whatever the registry
  // actually loaded, so a configured MCP server shows up without a UI change.
  // Fetching only while open and enabled keeps the daemon from starting tool
  // servers for someone who never looks.
  useEffect(() => {
    if (!open || !toolsEnabled) {
      setToolsListing(null);
      setToolsFailed(false);
      return;
    }
    let cancelled = false;
    setToolsListing(null);
    setToolsFailed(false);
    api
      .getTools()
      .then((listing) => {
        if (!cancelled) setToolsListing(listing);
      })
      .catch(() => {
        if (!cancelled) setToolsFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [open, toolsEnabled]);

  const [toolSaveFailed, setToolSaveFailed] = useState(false);

  async function setToolPermission(tool: ToolInfo, next: ToolInfo["permission"]) {
    if (!toolsListing) return;
    // A choice equal to what the tool does by default is not stored: the
    // override map then only lists real decisions, and a later change to the
    // defaults still reaches tools the user never touched.
    const defaultPermission = tool.access === "read" ? "allow" : "ask";
    const overrides = { ...toolsListing.overrides };
    if (next === defaultPermission) delete overrides[tool.name];
    else overrides[tool.name] = next;
    setToolSaveFailed(false);
    try {
      await api.updateConfig({ tool_overrides: overrides });
      setToolsListing(await api.getTools());
    } catch {
      setToolSaveFailed(true);
    }
  }

  const keyFields: Record<
    KeyProvider,
    { placeholder: string; value: string; set: (v: string) => void; configured?: boolean }
  > = {
    groq: {
      placeholder: "gsk_...",
      value: groqKey,
      set: setGroqKey,
      configured: status?.config.groq_configured,
    },
    gemini: {
      placeholder: "AIza...",
      value: geminiKey,
      set: setGeminiKey,
      configured: status?.config.gemini_configured,
    },
    openrouter: {
      placeholder: "sk-or-...",
      value: openrouterKey,
      set: setOpenrouterKey,
      configured: status?.config.openrouter_configured,
    },
  };
  const field = keyTarget ? keyFields[keyTarget] : null;

  function closeKeyDialog() {
    // A key typed and then abandoned must not linger in memory, nor be sent
    // along with the next save.
    field?.set("");
    setKeyTarget(null);
  }

  async function saveKey() {
    if (!field?.value.trim()) return;
    if (await handleSaveKeys()) setKeyTarget(null);
  }

  return (
    <Dialog
      open={open}
      title={copy.settings.title}
      closeLabel={copy.settings.close}
      // While the key pop-up is over this dialog, Escape and outside clicks
      // belong to the pop-up: both dialogs listen on the document, and
      // without this one keypress would close the two.
      onClose={keyTarget ? () => undefined : onClose}
    >
      {/* Appearance first: it is the cheapest change and the one a user is
          most likely to have come for. Keys are the long task. */}
      <section className="settings-group">
        <h3 className="settings-group-title">{copy.settings.appearance}</h3>

        <div className="settings-row">
          <span className="settings-row-label">{copy.settings.theme}</span>
          <button
            type="button"
            className="settings-choice"
            aria-label={
              theme === "dark" ? copy.topbar.switchToLight : copy.topbar.switchToDark
            }
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
          >
            {theme === "dark" ? <MoonIcon /> : <SunIcon />}
            {theme === "dark" ? copy.topbar.darkTitle : copy.topbar.lightTitle}
          </button>
        </div>

        <div className="settings-row">
          <span className="settings-row-label">{copy.settings.language}</span>
          <button
            type="button"
            className="settings-choice"
            aria-label={copy.topbar.switchLangTitle}
            onClick={() => setLocale((prev) => (prev === "pt-BR" ? "en" : "pt-BR"))}
          >
            {/* Language names stay in their own language, never translated:
                someone stranded in a tongue they cannot read finds their way
                out by recognising "Português", not by reading "Portuguese". */}
            {locale === "pt-BR" ? "Português" : "English"}
          </button>
        </div>
      </section>

      {/* The view header this replaces was built for a full screen: an h2 in
          the same size as the dialog's own title, which made the section
          compete with the window containing it. Inside a dialog it is a
          group, like Appearance above. */}
      <section className="settings-group">
        <h3 className="settings-group-title">{copy.providersView.title}</h3>
        <p className="settings-group-note">{copy.providersView.subtitle}</p>

          <div className="ledger">
            <div className="ledger-head providers-columns">
              <span>{copy.providersView.colEngine}</span>
              <span>{copy.providersView.colModel}</span>
              <span>{copy.providersView.colState}</span>
            </div>
            {status?.providers.map((p) => {
              // Only cloud engines have a key to enter - the local engine
              // needs a model, not a key.
              const keyProvider: KeyProvider | null =
                p.name === "groq" || p.name === "gemini" || p.name === "openrouter"
                  ? p.name
                  : null;
              const rowProps = keyProvider
                ? {
                    role: "button" as const,
                    tabIndex: 0,
                    title: copy.providersView.enterKey(formatProviderName(copy, p.name)),
                    onClick: () => setKeyTarget(keyProvider),
                    onKeyDown: (e: React.KeyboardEvent) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setKeyTarget(keyProvider);
                      }
                    },
                  }
                : {};
              return (
              <div
                key={p.name}
                className={`ledger-row providers-columns${keyProvider ? " ledger-row-action" : ""}`}
                {...rowProps}
              >
                <div className="cell-title">{formatProviderName(copy, p.name)}</div>
                <div className="cell-mono cell-truncate" title={p.model}>
                  {p.model}
                </div>
                <div>
                  {p.cooldown_remaining_s > 0 ? (
                    <span className="tag tag-warn">
                      Em pausa ({p.cooldown_remaining_s.toFixed(0)}s)
                    </span>
                  ) : p.available ? (
                    <span className="tag tag-safe">
                      {copy.providersView.available}
                    </span>
                  ) : p.configured ? (
                    <span className="tag tag-neutral">
                      {p.name === "local"
                        ? copy.providersView.stopped
                        : (p.last_error ?? copy.providersView.unavailable)}
                    </span>
                  ) : (
                    <span className="tag tag-neutral">
                      {copy.providersView.noKey}
                    </span>
                  )}
                </div>
              </div>
              );
            })}
          </div>

        {keysFeedback && <p className="feedback-note settings-feedback">{keysFeedback}</p>}
      </section>

      <section className="settings-group">
        <h3 className="settings-group-title">{copy.settings.tools}</h3>
        <p className="settings-group-note">{copy.settings.toolsNote}</p>
        <div className="settings-row">
          <span className="settings-row-label">{copy.settings.tools}</span>
          <button
            type="button"
            role="switch"
            className="settings-switch"
            aria-checked={toolsEnabled}
            aria-label={copy.settings.tools}
            title={toolsEnabled ? copy.settings.toolsOn : copy.settings.toolsOff}
            onClick={() => onToggleTools(!toolsEnabled)}
          />
        </div>

        {toolsEnabled && (
          <>
            <h4 className="tools-active-title">{copy.settings.toolsActiveTitle}</h4>
            {toolsFailed ? (
              <p className="tools-status">{copy.settings.toolsLoadError}</p>
            ) : !toolsListing ? (
              <p className="tools-status">{copy.settings.toolsLoading}</p>
            ) : toolsListing.tools.length === 0 ? (
              <p className="tools-status">{copy.settings.toolsEmpty}</p>
            ) : (
              <ul className="tools-list">
                {toolsListing.tools.map((tool) => (
                  <li key={tool.name} className="tools-item">
                    <div className="tools-item-head">
                    <span className="tools-item-name">
                      {tool.raw_name}
                      {/* "tico" is the app itself: naming it beside its own tools
                          says nothing. Only external servers need an origin. */}
                      {tool.provider !== "tico" && (
                        <span className="tools-item-provider">{tool.provider}</span>
                      )}
                    </span>
                    <select
                      className="tools-perm"
                      data-permission={tool.permission}
                      value={tool.permission}
                      aria-label={copy.settings.toolPermissionLabel(tool.raw_name)}
                      onChange={(e) =>
                        void setToolPermission(tool, e.target.value as ToolInfo["permission"])
                      }
                    >
                      <option value="allow">{copy.settings.toolPermission.allow}</option>
                      <option value="ask">{copy.settings.toolPermission.ask}</option>
                      <option value="deny">{copy.settings.toolPermission.deny}</option>
                    </select>
                    </div>
                    {(copy.settings.toolDescriptions[tool.name] ?? tool.description) && (
                      <span className="tools-item-desc">
                        {copy.settings.toolDescriptions[tool.name] ?? tool.description}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {toolSaveFailed && (
              <p className="tools-status">{copy.settings.toolSaveError}</p>
            )}
            {toolsListing?.model_supports_tools === false && (
              <p className="tools-status">
                {copy.settings.toolsModelUnsupported(
                  toolsListing.model_id ?? "?",
                )}
              </p>
            )}
            {toolsListing &&
              Object.entries(toolsListing.errors).map(([provider, reason]) => (
                <p key={provider} className="tools-status">
                  {copy.settings.toolsProviderError(provider, reason)}
                </p>
              ))}
          </>
        )}
      </section>

      {keyTarget && field && (
        <Dialog
          open
          title={copy.providersView.keyDialogTitle(formatProviderName(copy, keyTarget))}
          closeLabel={copy.settings.close}
          onClose={closeKeyDialog}
          size="small"
        >
          <form
            className="key-form"
            onSubmit={(e) => {
              e.preventDefault();
              void saveKey();
            }}
          >
            <p className="key-form-state">
              {field.configured
                ? copy.providersView.configured
                : copy.providersView.notConfigured}
            </p>
            <input
              type="password"
              className="text-field"
              data-autofocus
              autoComplete="off"
              spellCheck={false}
              aria-label={copy.providersView.keyDialogTitle(formatProviderName(copy, keyTarget))}
              placeholder={field.placeholder}
              value={field.value}
              onChange={(e) => field.set(e.target.value)}
            />
            <p className="key-form-note">{copy.providersView.keyStoredNote}</p>
            <div className="key-form-actions">
              <button type="button" className="action-btn" onClick={closeKeyDialog}>
                {copy.providersView.cancelBtn}
              </button>
              <button
                type="submit"
                className="action-btn action-btn-primary"
                disabled={!field.value.trim()}
              >
                <KeyIcon />
                {copy.providersView.saveKeyBtn}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </Dialog>
  );
}
