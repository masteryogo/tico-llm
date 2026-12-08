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
} from "./api";
import { MarkdownProse } from "./markdown";
import { Locale, MESSAGES, readInitialLocale, UiCopy } from "./i18n";

type Tab = "chat" | "models" | "rag" | "providers";
type ThemeMode = "light" | "dark";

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

/** Display name for a routing provider, falling back to the raw id. */
function formatProviderName(copy: UiCopy, raw?: string | null): string {
  if (!raw) return copy.connectingEngine;
  return copy.providersMap[raw] ?? raw;
}

function TrashIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M3.5 4.5h9M6 4.5V3a.5.5 0 0 1 .5-.5h3a.5.5 0 0 1 .5.5v1.5m-5 0 .5 8.5a.5.5 0 0 0 .5.5h4a.5.5 0 0 0 .5-.5l.5-8.5"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function SunIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="3" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="M8 1.75v1.5M8 12.75v1.5M1.75 8h1.5M12.75 8h1.5M3.58 3.58l1.06 1.06M11.36 11.36l1.06 1.06M12.42 3.58l-1.06 1.06M4.64 11.36l-1.06 1.06"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M13.2 10.1A5.5 5.5 0 0 1 5.9 2.8a5.5 5.5 0 1 0 7.3 7.3Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);
  const [locale, setLocale] = useState<Locale>(readInitialLocale);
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
  const [busyLocal, setBusyLocal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bootstrap, setBootstrap] = useState<Bootstrap | null>(null);

  // RAG workbench state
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
    } else {
      setError(bootstrap.detail);
    }
  }, [bootstrap, refreshAll]);

  useEffect(() => {
    const timer = setInterval(() => {
      api
        .getStatus()
        .then((st) => {
          setStatus(st);
          setError(null);
        })
        .catch(() => {});
    }, 6000);
    return () => clearInterval(timer);
  }, []);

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
      meta.setAttribute("content", theme === "dark" ? "#161b22" : "#eef1f4");
    }
  }, [theme]);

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
      setError(String(e));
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
      setError(String(e));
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
      setError(String(e));
    }
  }

  async function changeMode(nextMode: RoutingMode) {
    setMode(nextMode);
    try {
      await api.updateConfig({ routing_mode: nextMode });
      await refreshAll();
    } catch (e) {
      setError(String(e));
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
      setError(String(e));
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
      setError(String(e));
      setMessages((prev) => prev.slice(0, -1));
    } finally {
      setSending(false);
    }
  }

  async function handleIngestPath() {
    if (!ragPath.trim()) return;
    setError(null);
    try {
      const res = await api.ingestPath(ragPath.trim(), true);
      setRagPath("");
      setRagFeedback(`Caminho indexado (${res.ingested} arquivo(s)).`);
      setTimeout(() => setRagFeedback(null), 3500);
      await refreshAll();
    } catch (e) {
      setError(String(e));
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
      setError(String(e));
    }
  }

  async function handleSearchRag() {
    if (!ragQuery.trim()) return;
    setError(null);
    try {
      const hits = await api.searchRag(ragQuery.trim(), 5);
      setRagHits(hits);
    } catch (e) {
      setError(String(e));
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
      setError(String(e));
    }
  }

  const localReady = status?.local_runtime.state === "ready";
  const activeLocalModel = status?.local_runtime.model_id;
  const chatCatalog = catalog.filter((c) => c.model.role !== "embedding");
  const configuredCloudCount =
    status?.providers.filter((p) => p.name !== "local" && p.configured).length ?? 0;

  // Swap-Safety Gauge geometry
  const ramTotal = status?.hardware.ram_total_gb ?? 8;
  const safeCeiling = status?.hardware.safe_ram_budget_gb ?? 5.5;
  const reservePct = Math.max(10, Math.min(55, ((ramTotal - safeCeiling) / ramTotal) * 100));
  const activeRssGb = localReady ? (status?.local_runtime.rss_mb ?? 0) / 1024 : 0;
  const plannedRamGb = status?.recommended.estimated_ram_gb ?? 0;
  const usablePct = 100 - reservePct;
  const activeFillPct = Math.min(usablePct, (activeRssGb / ramTotal) * 100);
  const plannedFillPct = Math.min(usablePct, (plannedRamGb / ramTotal) * 100);

  return (
    <div className="shell">
      <aside className="rail">
        <div className="rail-top">
          <h1 className="brand-mark">Tico</h1>
          <div className="rail-top-actions">
            <span className="daemon-indicator" title={getDaemonUrl()}>
              <span
                className={`status-dot ${status ? "status-dot-online" : "status-dot-offline"}`}
              />
              {status ? `v${status.version}` : "offline"}
            </span>
            <button
              type="button"
              className="theme-toggle"
              aria-label={theme === "dark" ? copy.topbar.switchToLight : copy.topbar.switchToDark}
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

        <nav className="rail-nav" aria-label={copy.nav.ariaLabel}>
          <button
            type="button"
            className={`rail-tab ${tab === "chat" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("chat")}
          >
            <span>{copy.nav.chat}</span>
            <span className="rail-count">{conversations.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "models" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("models")}
          >
            <span>{copy.nav.models}</span>
            <span className="rail-count">{chatCatalog.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "rag" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("rag")}
          >
            <span>{copy.nav.rag}</span>
            <span className="rail-count">{documents.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "providers" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("providers")}
          >
            <span>{copy.nav.providers}</span>
            <span className="rail-count">{configuredCloudCount}/3</span>
          </button>
        </nav>

        <div className="rail-history-wrap">
          <div className="rail-section-bar">
            <span className="rail-section-title">{copy.history.title}</span>
            <button type="button" className="new-conv-btn" onClick={createNewConversation}>
              + Nova conversa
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
                  aria-label={`Excluir conversa ${c.title}`}
                  title={copy.history.deleteTitle}
                  onClick={() => removeConversation(c.id)}
                >
                  <TrashIcon />
                </button>
              </div>
            ))}
          </div>
        </div>

        <section className="swap-meter" aria-label={copy.meter.ariaLabel}>
          <div className="meter-header">
            <span className="meter-title">{copy.meter.title}</span>
            <span className="meter-backend">
              {status ? status.hardware.best_backend : copy.meter.noReading}
            </span>
          </div>

          <div className="meter-readout">
            <span className="meter-primary-num">
              {localReady
                ? `${activeRssGb.toFixed(2)} GB ativos`
                : status
                  ? `${plannedRamGb.toFixed(2)} GB previstos`
                  : "0.00 GB"}
            </span>
            <span className="meter-ceiling-num">
              teto {safeCeiling.toFixed(1)} / {ramTotal.toFixed(1)} GB
            </span>
          </div>

          <div
            className="meter-track"
            title={copy.meter.trackTitle(safeCeiling.toFixed(2), ramTotal.toFixed(2))}
          >
            {localReady ? (
              <div className="meter-fill-active" style={{ width: `${activeFillPct}%` }} />
            ) : (
              <div className="meter-fill-planned" style={{ width: `${plannedFillPct}%` }} />
            )}
            <div className="meter-reserve-zone" style={{ width: `${reservePct}%` }} />
          </div>

          <div className="meter-caption">
            <span className="meter-model-id">
              {localReady
                ? activeLocalModel
                : (status?.recommended.model.id ?? copy.meter.stoppedServer)}
            </span>
            <span>{localReady ? copy.meter.inMemory : copy.meter.stopped}</span>
          </div>

          <button
            type="button"
            className={`action-btn ${localReady ? "action-btn-danger" : "action-btn-primary"}`}
            disabled={!status || busyLocal}
            onClick={() => toggleLocalRuntime()}
          >
            {busyLocal
              ? copy.meter.preparing
              : localReady
                ? copy.meter.unload
                : `Carregar ${status?.recommended.model.id ?? copy.meter.localFallbackName}`}
          </button>
        </section>
      </aside>

      <main className="workspace">
        <header className="instrument-bar">
          <div className="route-switch" role="group" aria-label={copy.topbar.routeGroupAria}>
            {(["local", "auto", "cloud_free"] as RoutingMode[]).map((m) => {
              const active = mode === m;
              return (
                <button
                  key={m}
                  type="button"
                  className={`route-option ${active ? "route-option-active" : ""}`}
                  aria-pressed={active}
                  onClick={() => changeMode(m)}
                >
                  {active && <span className="route-pip" />}
                  {copy.topbar.modes[m]}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={useRag}
            className="doc-switch"
            onClick={() => setUseRag((v) => !v)}
          >
            <span>Consultar documentos ({documents.length})</span>
            <span className={`switch-track ${useRag ? "switch-track-on" : ""}`}>
              <span className="switch-thumb" />
            </span>
          </button>
        </header>

        <section className="stage">
          <div className="stage-inner">
            {bootstrap?.problem ? (
              <div className="fault-banner fault-banner-blocking" role="alert">
                <div className="fault-text">
                  <strong>{copy.bootstrap[bootstrap.problem]}</strong>
                  <span>{bootstrap.detail}</span>
                </div>
                <button type="button" className="action-btn" onClick={retryBootstrap}>
                  Tentar novamente
                </button>
              </div>
            ) : (
              error && (
                <div className="fault-banner" role="alert">
                  <span>{error}</span>
                  <button type="button" className="action-btn" onClick={refreshAll}>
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
                    <p className="briefing-copy">
                      {status
                        ? copy.briefing.connected(
                            status.hardware.cpu_brand,
                            status.hardware.safe_ram_budget_gb.toFixed(1)
                          )
                        : copy.briefing.disconnected}
                    </p>

                    <div className="starter-list">
                      {copy.briefing
                        .starters(copy.topbar.modes[mode], documents.length)
                        .map((starter) => (
                          <button
                            key={starter.prompt}
                            type="button"
                            className="starter-row"
                            onClick={() =>
                              applyStarterPrompt(starter.prompt, starter.enableDocs)
                            }
                          >
                            <span>{starter.label}</span>
                            <span className="starter-tag">{starter.tag}</span>
                          </button>
                        ))}
                    </div>
                  </div>
                ) : (
                  <div className="turn-stream">
                    {messages.map((m, idx) =>
                      m.role === "user" ? (
                        <div key={idx} className="turn-user">
                          {m.content}
                        </div>
                      ) : (
                        <article key={idx} className="turn-assistant">
                          <div className="provenance-line">
                            <span className="provenance-engine">
                              <span
                                className={
                                  m.provider === "local" ? "engine-pip-local" : "engine-pip-cloud"
                                }
                              />
                              {formatProviderName(copy, m.provider)}
                            </span>
                            {m.model && <span className="provenance-mono">{m.model}</span>}
                            {m.latency_ms ? (
                              <span className="provenance-mono">{m.latency_ms.toFixed(0)} ms</span>
                            ) : null}
                            {m.fallback_used && (
                              <span className="fallback-flag">{copy.chat.fallback429}</span>
                            )}
                          </div>

                          <MarkdownProse
                            content={m.content}
                            streaming={sending && idx === messages.length - 1}
                          />

                          {m.rag_sources && m.rag_sources.length > 0 && (
                            <details className="sources-disclosure">
                              <summary className="sources-summary">
                                Fontes locais consultadas ({m.rag_sources.length})
                              </summary>
                              <div className="sources-list">
                                {m.rag_sources.map((s) => (
                                  <div key={s.chunk_id} className="source-excerpt">
                                    <div className="source-excerpt-head">
                                      <span>
                                        {s.title} (trecho {s.chunk_index + 1})
                                      </span>
                                      <span className="provenance-mono">
                                        {s.method === "hybrid" ? copy.chat.hybridMethod : copy.chat.bm25Method} (
                                        {s.score})
                                      </span>
                                    </div>
                                    <div className="source-excerpt-text">
                                      {s.content.slice(0, 260)}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </details>
                          )}
                        </article>
                      )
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
                              <span className="tag tag-recommended">{copy.modelsView.recommended}</span>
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
                            {item.plan.fits_safely ? copy.modelsView.safe : copy.modelsView.swapRisk}
                          </span>
                          <div className="cell-mono-sub">
                            est. {item.plan.estimated_total_gb.toFixed(2)} GB
                          </div>
                        </div>

                        <div className="cell-action">
                          {item.model.role === "embedding" ? (
                            <span className="tag tag-neutral">
                              {item.downloaded ? copy.modelsView.embeddingsReady : copy.modelsView.onDemand}
                            </span>
                          ) : isRunning ? (
                            <button
                              type="button"
                              className="action-btn action-btn-danger"
                              disabled={busyLocal}
                              onClick={() => toggleLocalRuntime()}
                            >
                              Descarregar
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="action-btn"
                              disabled={busyLocal}
                              onClick={() => toggleLocalRuntime(item.model.id)}
                            >
                              {item.downloaded ? copy.modelsView.loadInMemory : copy.modelsView.downloadAndLoad}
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
                      >
                        Indexar caminho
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
                      <button type="button" className="action-btn" onClick={handleSearchRag}>
                        Buscar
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
                            <div className="source-excerpt-text">{h.content.slice(0, 220)}</div>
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
                        Salvar nota
                      </button>
                      {ragFeedback && <span className="feedback-note">{ragFeedback}</span>}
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
                        Nenhum documento indexado. Adicione um caminho ou salve uma nota acima.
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
                            Remover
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
                  <p className="view-subtitle">
                    {copy.providersView.subtitle}
                  </p>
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
                          <span className="tag tag-safe">{copy.providersView.available}</span>
                        ) : p.configured ? (
                          <span className="tag tag-neutral">
                            {p.name === "local" ? copy.providersView.stopped : (p.last_error ?? copy.providersView.unavailable)}
                          </span>
                        ) : (
                          <span className="tag tag-neutral">{copy.providersView.noKey}</span>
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
                        {status?.config.groq_configured ? copy.providersView.configured : copy.providersView.notConfigured}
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
                        {status?.config.gemini_configured ? copy.providersView.configured : copy.providersView.notConfigured}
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
                        {status?.config.openrouter_configured ? copy.providersView.configured : copy.providersView.notConfigured}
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
                      Salvar chaves
                    </button>
                    {keysFeedback && <span className="feedback-note">{keysFeedback}</span>}
                  </div>
                </div>
              </>
            )}
          </div>
        </section>

        {tab === "chat" && (
          <footer className="composer-wrap">
            <div className="composer-frame">
              <textarea
                ref={composerRef}
                rows={2}
                className="composer-input"
                placeholder={copy.composer.placeholder}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
              />
              <div className="composer-bar">
                <span className="composer-hint">
                  {useRag && documents.length === 0
                    ? copy.composer.ragEmptyHint
                    : copy.composer.shortcutHint}
                </span>
                <button
                  type="button"
                  className="action-btn action-btn-primary"
                  disabled={sending || !input.trim()}
                  onClick={handleSend}
                >
                  {sending ? copy.composer.sending : copy.composer.send}
                </button>
              </div>
            </div>
          </footer>
        )}
      </main>
    </div>
  );
}
