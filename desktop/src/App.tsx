import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  Bootstrap,
  CatalogItem,
  ChatMessage,
  Conversation,
  DaemonStatus,
  DocumentRecord,
  RetrievedChunk,
  RoutingMode,
  getDaemonUrl,
  initDaemonConnection,
  streamChat,
  DaemonError,
} from "./api";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { VramMeter } from "./components/VramMeter";
import { diskUsedGb } from "./diskUsage";
import { Composer } from "./components/Composer";
import { ContextPanel } from "./components/ContextPanel";
import { formatProviderName } from "./providerName";
import { MessageTurn } from "./components/MessageTurn";
import { Locale, MESSAGES, readInitialLocale, UiCopy } from "./i18n";
import {
  DownloadIcon,
  FolderPlusIcon,
  KeyIcon,
  NotePlusIcon,
  PlayIcon,
  PowerOffIcon,
  PromptSparkIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
} from "./icons";

type Tab = "chat" | "models" | "rag" | "providers";
type ThemeMode = "light" | "dark";

/**
 * Turn anything thrown into a sentence in the user's language.
 *
 * A DaemonError carries a stable code the daemon chose; everything else is a
 * browser or network failure whose text we cannot translate, so it is shown
 * as-is rather than hidden behind a vague phrase.
 */
function describeError(e: unknown, copy: UiCopy): string {
  if (e instanceof DaemonError) {
    const known = copy.daemonError[e.code as keyof UiCopy["daemonError"]];
    return known ?? e.message;
  }
  return String(e);
}

function readInitialTheme(): ThemeMode {
  if (typeof document !== "undefined") {
    const attr = document.documentElement.getAttribute("data-theme");
    if (attr === "dark" || attr === "light") return attr;
  }
  try {
    const saved = localStorage.getItem("tico-theme");
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    // Storage access can fail in restricted contexts
  }
  if (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-color-scheme: dark)").matches
  ) {
    return "dark";
  }
  return "light";
}

function readInitialRailCollapsed(): boolean {
  try {
    return localStorage.getItem("tico-rail") === "collapsed";
  } catch {
    return false;
  }
}

/** Display name for a routing provider, falling back to the raw id. */
export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);
  const [locale, setLocale] = useState<Locale>(readInitialLocale);
  const [railCollapsed, setRailCollapsed] = useState<boolean>(readInitialRailCollapsed);
  const copy = MESSAGES[locale];
  const [tab, setTab] = useState<Tab>("chat");
  const [status, setStatus] = useState<DaemonStatus | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);

  const [mode, setMode] = useState<RoutingMode>("auto");
  const [useRag, setUseRag] = useState(false);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  // True while the stream pacer holds a block, so the transcript can show
  // that the pause is deliberate rather than a hang. See streamPacing.ts.
  const [holding, setHolding] = useState(false);
  const [busyLocal, setBusyLocal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bootstrap, setBootstrap] = useState<Bootstrap | null>(null);

  // RAG workbench state
  const [ingesting, setIngesting] = useState(false);
  const [ragPath, setRagPath] = useState("");
  const [ragNoteTitle, setRagNoteTitle] = useState("");
  const [ragNoteText, setRagNoteText] = useState("");
  const [ragQuery, setRagQuery] = useState("");
  const [ragHits, setRagHits] = useState<RetrievedChunk[]>([]);
  const [ragFeedback, setRagFeedback] = useState<string | null>(null);

  // Providers state
  const [groqKey, setGroqKey] = useState("");
  const [geminiKey, setGeminiKey] = useState("");
  const [openrouterKey, setOpenrouterKey] = useState("");
  const [keysFeedback, setKeysFeedback] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  async function retryBootstrap() {
    setError(null);
    setBootstrap(await initDaemonConnection());
  }

  // Memoised so the mount effect can depend on it honestly; it only changes
  // when the locale does, because the error copy is locale-specific.
  const isDownloading = Boolean(status?.local_runtime.download);

  const refreshAll = useCallback(async () => {
    try {
      const [st, cat, convs, docs] = await Promise.all([
        api.getStatus(),
        api.getCatalog(),
        api.listConversations(),
        api.listDocuments(),
      ]);
      setStatus(st);
      setMode(st.config.routing_mode);
      setCatalog(cat.items);
      setConversations(convs);
      setDocuments(docs);
      setError(null);
    } catch {
      setError(copy.errors.daemonOffline(getDaemonUrl()));
    }
  }, [copy]);

  useEffect(() => {
    let cancelled = false;
    // Resolve the daemon URL and token through the shell before the first
    // request: until this settles, api calls would use the fallback URL and
    // send no Authorization header.
    initDaemonConnection().then((report) => {
      if (!cancelled) setBootstrap(report);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!bootstrap) return;
    if (bootstrap.ready) {
      refreshAll();
    } else if (bootstrap.problem) {
      setError(copy.bootstrapFix[bootstrap.problem]);
    } else {
      setError(bootstrap.detail);
    }
  }, [bootstrap, refreshAll, copy]);

  useEffect(() => {
    const timer = setInterval(() => {
      api
        .getStatus()
        .then((st) => {
          setStatus(st);
          setError(null);
        })
        .catch(() => {});
      // 6 s is fine for idle telemetry but far too slow to read as progress,
      // so poll every second while a download is actually moving.
    }, isDownloading ? 1000 : 6000);
    return () => clearInterval(timer);
    // Depend on the boolean, not on the progress object: the object's identity
    // changes on every poll, which would tear down and rebuild the interval
    // each second instead of switching cadence once.
  }, [isDownloading]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", locale);
    try {
      localStorage.setItem("tico-lang", locale);
    } catch {
      // Ignore storage write errors
    }
  }, [locale]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("tico-theme", theme);
    } catch {
      // Ignore storage write errors
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", theme === "dark" ? "#111419" : "#eceff3");
    }
  }, [theme]);

  useEffect(() => {
    try {
      localStorage.setItem("tico-rail", railCollapsed ? "collapsed" : "expanded");
    } catch {
      // Ignore storage write errors
    }
  }, [railCollapsed]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function selectConversation(convId: string) {
    setActiveConvId(convId);
    setTab("chat");
    try {
      const msgs = await api.getMessages(convId);
      setMessages(msgs);
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function createNewConversation() {
    try {
      const conv = await api.createConversation(copy.history.defaultTitle);
      setConversations((prev) => [conv, ...prev]);
      setActiveConvId(conv.id);
      setMessages([]);
      setTab("chat");
      composerRef.current?.focus();
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function removeConversation(convId: string) {
    try {
      await api.deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function changeMode(nextMode: RoutingMode) {
    setMode(nextMode);
    try {
      await api.updateConfig({ routing_mode: nextMode });
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function toggleLocalRuntime(modelId?: string) {
    setBusyLocal(true);
    setError(null);
    try {
      if (!modelId && status?.local_runtime.state === "ready") {
        await api.stopLocal();
      } else {
        await api.startLocal(modelId ?? null, true);
      }
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
    } finally {
      setBusyLocal(false);
    }
  }

  function applyStarterPrompt(promptText: string, enableDocs = false) {
    if (enableDocs && documents.length > 0) {
      setUseRag(true);
    }
    setInput(promptText);
    composerRef.current?.focus();
  }

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || sending) return;

    setSending(true);
    setError(null);
    setInput("");

    let convId = activeConvId;
    if (!convId) {
      try {
        const created = await api.createConversation(trimmed.slice(0, 52));
        convId = created.id;
        setActiveConvId(created.id);
        setConversations((prev) => [created, ...prev]);
      } catch {
        convId = null;
      }
    }

    const historyPayload = [
      ...messages.map((m) => ({ role: m.role, content: m.content })),
      { role: "user", content: trimmed },
    ];

    setMessages((prev) => [
      ...prev,
      { role: "user", content: trimmed },
      { role: "assistant", content: "", provider: null, model: "" },
    ]);

    try {
      await streamChat(
        {
          messages: historyPayload,
          mode,
          use_rag: useRag,
          conversation_id: convId,
        },
        {
          onMeta: (meta) => {
            setMessages((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last && last.role === "assistant") {
                next[next.length - 1] = {
                  ...last,
                  provider: meta.provider,
                  model: meta.model,
                  fallback_used: meta.fallback_used,
                  latency_ms: meta.latency_ms,
                  rag_sources: meta.rag_sources ?? last.rag_sources,
                };
              }
              return next;
            });
          },
          onHolding: setHolding,
          onToken: (tok) => {
            setMessages((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last && last.role === "assistant") {
                next[next.length - 1] = { ...last, content: last.content + tok };
              }
              return next;
            });
          },
        }
      );
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
      setMessages((prev) => prev.slice(0, -1));
    } finally {
      setSending(false);
    }
  }

  async function handleIngestPath() {
    if (!ragPath.trim()) return;
    setError(null);
    // The daemon's ingest endpoint blocks until the whole path is indexed and
    // reports nothing in between, so the only honest signal is "working" -
    // a percentage here would be invented.
    setIngesting(true);
    try {
      const res = await api.ingestPath(ragPath.trim(), true);
      setRagPath("");
      setRagFeedback(copy.ragView.ingestedFeedback(res.ingested));
      setTimeout(() => setRagFeedback(null), 3500);
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
    } finally {
      setIngesting(false);
    }
  }

  async function handleIngestNote() {
    if (!ragNoteTitle.trim() || !ragNoteText.trim()) return;
    setError(null);
    try {
      await api.ingestText(
        ragNoteTitle.trim(),
        `note://${ragNoteTitle.trim()}`,
        ragNoteText.trim()
      );
      setRagNoteTitle("");
      setRagNoteText("");
      setRagFeedback(copy.ragView.noteSavedFeedback);
      setTimeout(() => setRagFeedback(null), 3500);
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function handleSearchRag() {
    if (!ragQuery.trim()) return;
    setError(null);
    try {
      const hits = await api.searchRag(ragQuery.trim(), 5);
      setRagHits(hits);
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function handleSaveKeys() {
    const patch: Record<string, unknown> = {};
    if (groqKey.trim()) patch.groq_api_key = groqKey.trim();
    if (geminiKey.trim()) patch.gemini_api_key = geminiKey.trim();
    if (openrouterKey.trim()) patch.openrouter_api_key = openrouterKey.trim();
    try {
      await api.updateConfig(patch);
      setGroqKey("");
      setGeminiKey("");
      setOpenrouterKey("");
      setKeysFeedback(copy.providersView.keysSavedFeedback);
      setTimeout(() => setKeysFeedback(null), 3500);
      await refreshAll();
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  const localReady = status?.local_runtime.state === "ready";
  const activeLocalModel = status?.local_runtime.model_id;
  const chatCatalog = catalog.filter((c) => c.model.role !== "embedding");
  const diskUsed = diskUsedGb(
    catalog.map((c) => ({ downloaded: c.downloaded, sizeGb: c.model.size_gb }))
  );
  const configuredCloudCount =
    status?.providers.filter((p) => p.name !== "local" && p.configured).length ?? 0;

  // Swap-Safety Gauge geometry
  const ramTotal = status?.hardware.ram_total_gb ?? 8;
  const safeCeiling = status?.hardware.safe_ram_budget_gb ?? 5.5;
  const reservePct = Math.max(
    10,
    Math.min(55, ((ramTotal - safeCeiling) / ramTotal) * 100)
  );
  const activeRssGb = localReady ? (status?.local_runtime.rss_mb ?? 0) / 1024 : 0;
  // startLocal() blocks for the whole download, so this field - polled from
  // /api/status, which never takes the runtime lock - is the only sign the
  // user gets that gigabytes are moving.
  const download = status?.local_runtime.download ?? null;
  const downloadPct =
    download && download.total_bytes > 0
      ? (download.downloaded_bytes / download.total_bytes) * 100
      : null;
  const plannedRamGb = status?.recommended.estimated_ram_gb ?? 0;
  const usablePct = 100 - reservePct;
  const activeFillPct = Math.min(usablePct, (activeRssGb / ramTotal) * 100);
  const plannedFillPct = Math.min(usablePct, (plannedRamGb / ramTotal) * 100);

  return (
    <div className={`shell ${railCollapsed ? "rail-collapsed" : ""}`}>
      <Sidebar
        copy={copy}
        locale={locale}
        setLocale={setLocale}
        theme={theme}
        setTheme={setTheme}
        railCollapsed={railCollapsed}
        setRailCollapsed={setRailCollapsed}
        tab={tab}
        setTab={setTab}
        diskUsedGb={diskUsed}
        documents={documents}
        useRag={useRag}
        configuredCloudCount={configuredCloudCount}
        conversations={conversations}
        activeConvId={activeConvId}
        createNewConversation={createNewConversation}
        selectConversation={selectConversation}
        removeConversation={removeConversation}
      />

      <main className="workspace">
        <TopBar
          copy={copy}
          mode={mode}
          changeMode={changeMode}
          useRag={useRag}
          setUseRag={setUseRag}
          documents={documents}
          localReady={localReady}
          activeRssGb={activeRssGb}
          plannedRamGb={plannedRamGb}
          safeCeiling={safeCeiling}
          hasReading={status !== null}
          chatCatalog={chatCatalog}
          activeLocalModel={activeLocalModel}
          recommendedId={status?.recommended.model.id ?? null}
          busyLocal={busyLocal}
          toggleLocalRuntime={toggleLocalRuntime}
        />

        <section className="stage">
          <div className="stage-inner">
            {bootstrap?.problem ? (
              <div className="fault-banner fault-banner-blocking" role="alert">
                <div className="fault-text">
                  <strong>{copy.bootstrap[bootstrap.problem]}</strong>
                  {/* The shell's own `detail` is English-only; the translated
                      line is what the user reads. */}
                  <span>{copy.bootstrapFix[bootstrap.problem]}</span>
                </div>
                <button type="button" className="action-btn" onClick={retryBootstrap}>
                  <RefreshIcon />
                  {copy.bootstrapRetry}
                </button>
              </div>
            ) : (
              error && (
                <div className="fault-banner" role="alert">
                  <span>{error}</span>
                  <button type="button" className="action-btn" onClick={refreshAll}>
                    <RefreshIcon />
                    Tentar novamente
                  </button>
                </div>
              )
            )}

            {tab === "chat" && (
              <>
                {messages.length === 0 ? (
                  <div className="briefing">
                    <h2 className="briefing-heading">{copy.briefing.heading}</h2>

                    <div className="starter-list">
                      {copy.briefing.starters(copy.topbar.modes[mode]).map((starter) => (
                        <button
                          key={starter.prompt}
                          type="button"
                          className="starter-row"
                          onClick={() =>
                            applyStarterPrompt(starter.prompt, starter.enableDocs)
                          }
                        >
                          <span className="starter-icon">
                            <PromptSparkIcon />
                          </span>
                          <span className="starter-label">{starter.label}</span>
                          <span className="starter-tag">{starter.tag}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="turn-stream">
                    {messages.map((m, idx) =>
                      <MessageTurn
                        key={idx}
                        copy={copy}
                        message={m}
                        isLast={idx === messages.length - 1}
                        sending={sending}
                        holding={holding}
                      />
                    )}
                    <div ref={endRef} />
                  </div>
                )}
              </>
            )}

            {tab === "models" && (
              <>
                <div className="view-header">
                  <h2 className="view-title">{copy.modelsView.title}</h2>
                  <p className="view-subtitle">
                    {copy.modelsView.subtitle(safeCeiling.toFixed(2))}
                  </p>
                </div>

                <VramMeter
                  copy={copy}
                  status={status}
                  localReady={localReady}
                  busyLocal={busyLocal}
                  toggleLocalRuntime={toggleLocalRuntime}
                  activeLocalModel={activeLocalModel}
                  activeRssGb={activeRssGb}
                  plannedRamGb={plannedRamGb}
                  safeCeiling={safeCeiling}
                  ramTotal={ramTotal}
                  activeFillPct={activeFillPct}
                  plannedFillPct={plannedFillPct}
                  reservePct={reservePct}
                  download={download}
                  downloadPct={downloadPct}
                />

                <div className="ledger">
                  <div className="ledger-head models-columns">
                    <span>{copy.modelsView.colModel}</span>
                    <span>{copy.modelsView.colPlan}</span>
                    <span>{copy.modelsView.colDiag}</span>
                    <span style={{ textAlign: "right" }}>{copy.ragView.colAction}</span>
                  </div>

                  {catalog.map((item) => {
                    const isRunning = localReady && activeLocalModel === item.model.id;
                    const gpuLabel =
                      item.plan.n_gpu_layers >= 999
                        ? copy.modelsView.gpuFull
                        : item.plan.n_gpu_layers > 0
                          ? `${item.plan.n_gpu_layers} cam. GPU`
                          : "CPU";

                    return (
                      <div key={item.model.id} className="ledger-row models-columns">
                        <div>
                          <div className="cell-title">
                            {item.model.display_name}
                            {item.recommended && (
                              <span className="tag tag-recommended">
                                {copy.modelsView.recommended}
                              </span>
                            )}
                          </div>
                          <div className="cell-note">{item.model.notes}</div>
                        </div>

                        <div>
                          <div className="cell-mono">
                            {item.model.size_gb.toFixed(2)} GB ({gpuLabel})
                          </div>
                          <div className="cell-mono-sub">
                            ctx {item.plan.ctx_size} ({item.plan.cache_type_k}/
                            {item.plan.cache_type_v})
                          </div>
                        </div>

                        <div>
                          <span
                            className={`tag ${item.plan.fits_safely ? "tag-safe" : "tag-risk"}`}
                          >
                            {item.plan.fits_safely
                              ? copy.modelsView.safe
                              : copy.modelsView.swapRisk}
                          </span>
                          <div className="cell-mono-sub">
                            est. {item.plan.estimated_total_gb.toFixed(2)} GB
                          </div>
                        </div>

                        <div className="cell-action">
                          {item.model.role === "embedding" ? (
                            <span className="tag tag-neutral">
                              {item.downloaded
                                ? copy.modelsView.embeddingsReady
                                : copy.modelsView.onDemand}
                            </span>
                          ) : isRunning ? (
                            <button
                              type="button"
                              className="action-btn action-btn-danger"
                              disabled={busyLocal}
                              onClick={() => toggleLocalRuntime()}
                            >
                              <PowerOffIcon />
                              {copy.modelsView.unloadShort}
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="action-btn"
                              disabled={busyLocal}
                              onClick={() => toggleLocalRuntime(item.model.id)}
                            >
                              {item.downloaded ? <PlayIcon /> : <DownloadIcon />}
                              {item.downloaded
                                ? copy.modelsView.loadInMemory
                                : copy.modelsView.downloadAndLoad}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}

            {tab === "rag" && (
              <>
                <div className="view-header">
                  <h2 className="view-title">{copy.ragView.title}</h2>
                  <p className="view-subtitle">{copy.ragView.subtitle}</p>
                </div>

                <div className="split-panels">
                  <div className="panel-section">
                    <h3 className="panel-heading">{copy.ragView.ingestHeading}</h3>
                    <p className="panel-desc">{copy.ragView.ingestDesc}</p>
                    <div className="inline-row">
                      <input
                        className="text-field"
                        placeholder={copy.ragView.ingestPlaceholder}
                        value={ragPath}
                        onChange={(e) => setRagPath(e.target.value)}
                      />
                      <button
                        type="button"
                        className="action-btn action-btn-primary"
                        onClick={handleIngestPath}
                        disabled={ingesting}
                        aria-busy={ingesting}
                      >
                        <FolderPlusIcon />
                        {ingesting ? copy.ragView.ingesting : copy.ragView.ingestBtn}
                      </button>
                    </div>

                    <h3 className="panel-heading" style={{ marginTop: 8 }}>
                      Testar busca BM25
                    </h3>
                    <div className="inline-row">
                      <input
                        className="text-field"
                        placeholder={copy.ragView.searchPlaceholder}
                        value={ragQuery}
                        onChange={(e) => setRagQuery(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") handleSearchRag();
                        }}
                      />
                      <button
                        type="button"
                        className="action-btn"
                        onClick={handleSearchRag}
                      >
                        <SearchIcon />
                        {copy.ragView.searchBtn}
                      </button>
                    </div>

                    {ragHits.length > 0 && (
                      <div className="sources-list">
                        {ragHits.map((h) => (
                          <div key={h.chunk_id} className="source-excerpt">
                            <div className="source-excerpt-head">
                              <span>
                                {h.title} (trecho {h.chunk_index + 1})
                              </span>
                              <span className="provenance-mono">
                                {h.method} ({h.score})
                              </span>
                            </div>
                            <div className="source-excerpt-text">
                              {h.content.slice(0, 220)}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="panel-section">
                    <h3 className="panel-heading">{copy.ragView.noteHeading}</h3>
                    <p className="panel-desc">{copy.ragView.noteDesc}</p>
                    <input
                      className="text-field"
                      placeholder={copy.ragView.noteTitlePlaceholder}
                      value={ragNoteTitle}
                      onChange={(e) => setRagNoteTitle(e.target.value)}
                    />
                    <textarea
                      className="text-field"
                      rows={5}
                      placeholder={copy.ragView.noteBodyPlaceholder}
                      value={ragNoteText}
                      onChange={(e) => setRagNoteText(e.target.value)}
                    />
                    <div className="inline-row">
                      <button
                        type="button"
                        className="action-btn action-btn-primary"
                        onClick={handleIngestNote}
                      >
                        <NotePlusIcon />
                        {copy.ragView.saveNoteBtn}
                      </button>
                      {ragFeedback && (
                        <span className="feedback-note">{ragFeedback}</span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="ledger">
                  <div className="ledger-head docs-columns">
                    <span>{copy.ragView.colDoc}</span>
                    <span>{copy.ragView.colChunks}</span>
                    <span>{copy.ragView.colSource}</span>
                    <span>{copy.ragView.colAction}</span>
                  </div>
                  {documents.length === 0 ? (
                    <div className="ledger-row">
                      <span className="cell-note">
                        {copy.ragView.emptyDocs}
                      </span>
                    </div>
                  ) : (
                    documents.map((d) => (
                      <div key={d.id} className="ledger-row docs-columns">
                        <div className="cell-title cell-truncate" title={d.title}>
                          {d.title}
                        </div>
                        <div className="cell-mono">{d.chunk_count}</div>
                        <div className="cell-mono cell-truncate" title={d.source}>
                          {d.source}
                        </div>
                        <div className="cell-action">
                          <button
                            type="button"
                            className="action-btn action-btn-danger"
                            onClick={async () => {
                              await api.deleteDocument(d.id);
                              await refreshAll();
                            }}
                          >
                            <TrashIcon />
                            {copy.ragView.removeBtn}
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </>
            )}

            {tab === "providers" && (
              <>
                <div className="view-header">
                  <h2 className="view-title">{copy.providersView.title}</h2>
                  <p className="view-subtitle">{copy.providersView.subtitle}</p>
                </div>

                <div className="ledger">
                  <div className="ledger-head providers-columns">
                    <span>{copy.providersView.colEngine}</span>
                    <span>{copy.providersView.colModel}</span>
                    <span>{copy.providersView.colState}</span>
                  </div>
                  {status?.providers.map((p) => (
                    <div key={p.name} className="ledger-row providers-columns">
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
                  ))}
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
              </>
            )}
          </div>
        </section>

        {tab === "chat" && (
          <>
            <ContextPanel copy={copy} documents={documents} useRag={useRag} />

            <Composer
              copy={copy}
              composerRef={composerRef}
              input={input}
              setInput={setInput}
              handleSend={handleSend}
              sending={sending}
              useRag={useRag}
              documents={documents}
            />
          </>
        )}
      </main>
    </div>
  );
}
