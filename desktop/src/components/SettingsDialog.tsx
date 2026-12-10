import { KeyIcon, MoonIcon, SunIcon } from "../icons";
import type { DaemonStatus } from "../api";
import type { Locale, UiCopy } from "../i18n";
import { formatProviderName } from "../providerName";
import { Dialog } from "./Dialog";

type ThemeMode = "light" | "dark";

function focusKeyField(id: string): void {
  const el = document.getElementById(id);
  if (!el) return;
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  // Focus without a second scroll fighting the smooth one above.
  el.focus({ preventScroll: true });
}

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
  handleSaveKeys: () => void;
  keysFeedback: string | null;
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
}: SettingsDialogProps) {
  return (
    <Dialog
      open={open}
      title={copy.settings.title}
      closeLabel={copy.settings.close}
      onClose={onClose}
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
              // The key form sits right below in this same dialog, so the row
              // does not open a second window over it: it takes you to the
              // field. Only cloud engines have one - the local engine needs a
              // model, not a key.
              const keyField = p.name === "local" ? null : `key-${p.name}`;
              const rowProps = keyField
                ? {
                    role: "button" as const,
                    tabIndex: 0,
                    title: copy.providersView.enterKey(formatProviderName(copy, p.name)),
                    onClick: () => focusKeyField(keyField),
                    onKeyDown: (e: React.KeyboardEvent) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        focusKeyField(keyField);
                      }
                    },
                  }
                : {};
              return (
              <div
                key={p.name}
                className={`ledger-row providers-columns${keyField ? " ledger-row-action" : ""}`}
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

          <div className="panel-section" style={{ maxWidth: 560 }}>
            <h3 className="panel-heading">{copy.providersView.keysHeading}</h3>
            <p className="panel-desc">{copy.providersView.keysDesc}</p>

            <label className="field-group">
              <span className="field-label">
                <span>{copy.providersMap.groq}</span>
                <span className="field-state">
                  {status?.config.groq_configured
                    ? copy.providersView.configured
                    : copy.providersView.notConfigured}
                </span>
              </span>
              <input
                type="password"
                className="text-field"
                id="key-groq"
                placeholder="gsk_..."
                value={groqKey}
                onChange={(e) => setGroqKey(e.target.value)}
              />
            </label>

            <label className="field-group">
              <span className="field-label">
                <span>{copy.providersMap.gemini}</span>
                <span className="field-state">
                  {status?.config.gemini_configured
                    ? copy.providersView.configured
                    : copy.providersView.notConfigured}
                </span>
              </span>
              <input
                type="password"
                className="text-field"
                id="key-gemini"
                placeholder="AIza..."
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
              />
            </label>

            <label className="field-group">
              <span className="field-label">
                <span>{copy.providersView.openrouterLabel}</span>
                <span className="field-state">
                  {status?.config.openrouter_configured
                    ? copy.providersView.configured
                    : copy.providersView.notConfigured}
                </span>
              </span>
              <input
                type="password"
                className="text-field"
                id="key-openrouter"
                placeholder="sk-or-..."
                value={openrouterKey}
                onChange={(e) => setOpenrouterKey(e.target.value)}
              />
            </label>

            <div className="inline-row">
              <button
                type="button"
                className="action-btn action-btn-primary"
                onClick={handleSaveKeys}
              >
                <KeyIcon />
                {copy.providersView.saveKeysBtn}
              </button>
              {keysFeedback && (
                <span className="feedback-note">{keysFeedback}</span>
              )}
            </div>
          </div>
      </section>
    </Dialog>
  );
}
