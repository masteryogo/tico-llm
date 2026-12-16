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
  ToolApproval,
  getDaemonUrl,
  initDaemonConnection,
  streamChat,
  isAbort,
  DaemonError,
} from "./api";
import { Dialog } from "./components/Dialog";
import { DevDocsPanel } from "./components/DevDocsPanel";
import { splitDocsets } from "./docsetGroups";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { VramMeter } from "./components/VramMeter";
import { RowMenu } from "./components/RowMenu";
import { SettingsDialog } from "./components/SettingsDialog";
import { diskUsedGb, formatGb } from "./diskUsage";
import { Composer } from "./components/Composer";
import { MessageTurn } from "./components/MessageTurn";
import { Locale, MESSAGES, readInitialLocale, UiCopy } from "./i18n";
import type { Tab } from "./tabs";
import {
  DownloadIcon,
  FolderPlusIcon,
  NotePlusIcon,
  PlayIcon,
  PromptSparkIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
} from "./icons";

/** Drop Tico's own provider prefix, as the settings list does: naming the app
 *  beside the app's own tools says nothing. */
function toolLabel(name: string): string {
  return name.startsWith("tico-") ? name.slice("tico-".length) : name;
}

/** The first non-empty line of a result, to stand for it in one row. */
function previewLine(preview: string): string {
  return preview.split("\n").find((line) => line.trim())?.trim() ?? "";
}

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
  const [settingsOpen, setSettingsOpen] = useState(false);
  // The conversation the user asked to delete, held until they confirm. The
  // whole record, not the id: the dialog names the conversation and counts
  // what is about to be lost, and both are gone from the list after the call.
  const [pendingDelete, setPendingDelete] = useState<Conversation | null>(null);
  const [pendingDeleteAll, setPendingDeleteAll] = useState(false);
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
  const [loadingModelName, setLoadingModelName] = useState<string | null>(null);
  const [noToolsWarningModel, setNoToolsWarningModel] = useState<string | null>(null);
  // Deleting is irreversible and the weights took a long download to get, so
  // the first click only arms the button; the second one, which names the
  // size being freed, is what deletes.
  const [error, setError] = useState<string | null>(null);
  const [bootstrap, setBootstrap] = useState<Bootstrap | null>(null);
  const [pendingApproval, setPendingApproval] = useState<ToolApproval | null>(null);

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
  // Held for the life of one answer so the stop button - and an unmount - can
  // cut the stream. Cleared in handleSend's finally.
  const abortRef = useRef<AbortController | null>(null);

  function handleStop() {
    abortRef.current?.abort();
  }

  async function retryBootstrap() {
    setError(null);
    setBootstrap(await initDaemonConnection());
  }

  // Memoised so the mount effect can depend on it honestly; it only changes
  // when the locale does, because the error copy is locale-specific.
  const isDownloading = Boolean(status?.local_runtime.download);
  const fastPoll = isDownloading || loadingModelName !== null;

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
      // so poll every second while a download or model load is moving.
    }, fastPoll ? 1000 : 6000);
    return () => clearInterval(timer);
    // Depend on the boolean, not on the progress object: the object's identity
    // changes on every poll, which would tear down and rebuild the interval
    // each second instead of switching cadence once.
  }, [fastPoll]);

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

  /** Asks first. The delete itself is confirmRemoveConversation. */
  function removeConversation(convId: string) {
    const conv = conversations.find((c) => c.id === convId);
    if (conv) setPendingDelete(conv);
  }

  async function confirmRemoveConversation() {
    const conv = pendingDelete;
    if (!conv) return;
    const convId = conv.id;
    setPendingDelete(null);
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

  function removeAllConversations() {
    if (conversations.length > 0) setPendingDeleteAll(true);
  }

  async function confirmRemoveAllConversations() {
    setPendingDeleteAll(false);
    try {
      await api.deleteAllConversations();
      setConversations([]);
      setActiveConvId(null);
      setMessages([]);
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
    const isUnloading = !modelId && status?.local_runtime.state === "ready";
    const targetId = modelId ?? status?.recommended.model.id ?? null;
    const targetItem = targetId
      ? catalog.find((c) => c.model.id === targetId)
      : undefined;
    const targetLabel =
      targetItem?.model.display_name ?? targetId ?? copy.meter.localFallbackName;

    setBusyLocal(true);
    setError(null);
    if (!isUnloading) {
      setLoadingModelName(targetLabel);
    }
    try {
      if (isUnloading) {
        await api.stopLocal();
        await refreshAll();
      } else {
        const nextRuntime = await api.startLocal(modelId ?? null, true);
        await refreshAll();
        if (nextRuntime.supports_tools === false) {
          setNoToolsWarningModel(nextRuntime.model_name ?? targetLabel);
        }
      }
    } catch (e) {
      setError(describeError(e, copy));
    } finally {
      setLoadingModelName(null);
      setBusyLocal(false);
    }
  }

  async function removeModel(modelId: string) {
    setBusyLocal(true);
    setError(null);
    try {
      await api.deleteModel(modelId);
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

  // The table lists what the user ingested; a docset is thousands of rows that
  // belong to the panel above, which installs and removes them as a unit.
  const { own: ownDocuments, docsetPages, docsetCount } = splitDocsets(documents);

  const toolsEnabled = status?.config.tools_enabled ?? false;

  async function handleToggleTools(next: boolean) {
    try {
      await api.updateConfig({ tools_enabled: next });
      const st = await api.getStatus();
      setStatus(st);
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  const fsRoots = status?.config.tool_fs_roots_list ?? [];

  // Sent as a list, never as a joined string: the separator is the daemon's
  // business, and guessing it here would break on the other platform.
  async function handleUpdateFsRoots(next: string[]) {
    try {
      await api.updateConfig({ tool_fs_roots: next });
      const st = await api.getStatus();
      setStatus(st);
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function resolveApproval(approved: boolean) {
    const approval = pendingApproval;
    if (!approval) return;
    setPendingApproval(null);
    try {
      await api.resolveToolApproval(approval.id, approved);
    } catch (e) {
      setError(describeError(e, copy));
    }
  }

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || sending) return;

    const controller = new AbortController();
    abortRef.current = controller;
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
      {
        role: "assistant",
        content: "",
        provider: null,
        model: "",
        // Empty, not absent: the turn was offered tools. An answer that used
        // none then says so, instead of looking identical to one that had no
        // tools to use -- which is how an invented file summary passed as read.
        tool_steps: toolsEnabled ? [] : undefined,
      },
    ]);

    try {
      await streamChat(
        {
          messages: historyPayload,
          mode,
          use_rag: useRag,
          conversation_id: convId,
          use_tools: toolsEnabled,
          interactive: toolsEnabled,
          language: locale,
          signal: controller.signal,
        },
        {
          onToolStep: (step) => {
            setMessages((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last && last.role === "assistant") {
                next[next.length - 1] = {
                  ...last,
                  tool_steps: [...(last.tool_steps ?? []), step],
                };
              }
              return next;
            });
          },
          onToolApproval: (approval) => setPendingApproval(approval),
          onThinking: (thought) => {
            setMessages((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last && last.role === "assistant") {
                next[next.length - 1] = {
                  ...last,
                  thinking: (last.thinking ?? "") + thought,
                };
              }
              return next;
            });
          },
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
      // Stopping is a choice, not a failure: keep whatever was streamed and
      // say nothing. Only a real error drops the empty assistant turn.
      if (isAbort(e)) {
        // Stopped before the first token: an empty bubble would be a ghost turn.
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          return last && last.role === "assistant" && !last.content.trim()
            ? prev.slice(0, -1)
            : prev;
        });
        await refreshAll();
      } else {
        setError(describeError(e, copy));
        setMessages((prev) => prev.slice(0, -1));
      }
    } finally {
      abortRef.current = null;
      setHolding(false);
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

  async function handleSaveKeys(): Promise<boolean> {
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
      return true;
    } catch (e) {
      setError(describeError(e, copy));
      return false;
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
        railCollapsed={railCollapsed}
        setRailCollapsed={setRailCollapsed}
        tab={tab}
        setTab={setTab}
        diskUsedGb={diskUsed}
        // Own files only: a single docset is thousands of pages, and mixing
        // them in meant the four titles the rail shows were DevDocs pages
        // rather than the notes the user actually ingested.
        documents={ownDocuments}
        docsetCount={docsetCount}
        useRag={useRag}
        configuredCloudCount={configuredCloudCount}
        openSettings={() => setSettingsOpen(true)}
        conversations={conversations}
        activeConvId={activeConvId}
        createNewConversation={createNewConversation}
        selectConversation={selectConversation}
        removeConversation={removeConversation}
        removeAllConversations={removeAllConversations}
      />

      <main className="workspace">
        <TopBar
          copy={copy}
          localReady={localReady}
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
                      <div key={idx}>
                        {/* The trace sits above the answer because that is when
                            it happened, and because it kept the per-message
                            actions from being the last thing in the turn. */}
                        {m.tool_steps?.length === 0 && m.content !== "" && (
                          <p className="tool-trace-empty">
                            {copy.toolRun.none}
                          </p>
                        )}
                        {m.tool_steps && m.tool_steps.length > 0 && (
                          <ol className="tool-trace">
                            {m.tool_steps.map((s, i) => {
                              const state = !s.executed
                                ? "denied"
                                : s.is_error
                                  ? "failed"
                                  : "ok";
                              const status =
                                state === "ok"
                                  ? copy.toolRun.ran
                                  : state === "failed"
                                    ? copy.toolRun.failed
                                    : copy.toolRun.denied;
                              return (
                                <li key={i} className="tool-trace-step" data-state={state}>
                                  <details>
                                    <summary className="tool-trace-summary">
                                      <span className="tool-trace-name">
                                        {toolLabel(s.tool)}
                                      </span>
                                      <span className="tool-trace-said">
                                        {/* On success this word is for screen
                                            readers only: the marker says it. */}
                                        <span className="tool-trace-status">{status}</span>
                                        {state !== "denied" &&
                                          previewLine(s.content_preview)}
                                      </span>
                                    </summary>
                                    <div className="tool-trace-detail">
                                      {s.arguments_keys.length > 0 && (
                                        <p className="tool-trace-args">
                                          {copy.toolRun.received(
                                            s.arguments_keys.join(", "),
                                          )}
                                        </p>
                                      )}
                                      {s.content_preview && (
                                        <pre className="tool-trace-preview">
                                          {s.content_preview}
                                        </pre>
                                      )}
                                      {state !== "ok" && (
                                        <p className="tool-trace-reason">{s.reason}</p>
                                      )}
                                    </div>
                                  </details>
                                </li>
                              );
                            })}
                          </ol>
                        )}
                        {m.thinking && m.thinking.trim().length > 0 && (
                          <details className="thinking-disclosure">
                            <summary className="thinking-summary">
                              <span className="thinking-label">
                                {idx === messages.length - 1 && sending && m.content === ""
                                  ? `Raciocinando (${m.thinking.length} chars)…`
                                  : `Raciocínio (${m.thinking.length} chars)`}
                              </span>
                            </summary>
                            <pre className="thinking-body">{m.thinking.trim()}</pre>
                          </details>
                        )}
                        <MessageTurn
                          copy={copy}
                          message={m}
                          isLast={idx === messages.length - 1}
                          sending={sending}
                          holding={holding}
                        />
                      </div>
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
                          {item.disk_bytes > 0 && (
                            <span className="tag tag-neutral tag-installed">
                              {copy.modelsView.installed(formatGb(item.disk_bytes))}
                            </span>
                          )}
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
                            <span className="tag tag-safe">{copy.modelsView.loaded}</span>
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
                          <RowMenu
                            copy={copy}
                            canDelete={item.disk_bytes > 0}
                            freeLabel={formatGb(item.disk_bytes)}
                            isRunning={isRunning}
                            busy={busyLocal}
                            onDelete={() => removeModel(item.model.id)}
                            onUnload={() => toggleLocalRuntime()}
                          />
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

                {/* The heading names the tool that reads this table, so
                    that the page says which corpus a question reaches.
                    DevDocs has its own page and its own tool. */}
                <h3 className="panel-heading">{copy.ragView.ownHeading}</h3>
                <p className="panel-desc">{copy.ragView.ownDesc}</p>

                <div className="ledger">
                  <div className="ledger-head docs-columns">
                    <span>{copy.ragView.colDoc}</span>
                    <span>{copy.ragView.colChunks}</span>
                    <span>{copy.ragView.colSource}</span>
                    <span>{copy.ragView.colAction}</span>
                  </div>
                  {ownDocuments.length === 0 ? (
                    <div className="ledger-row">
                      <span className="cell-note">
                        {copy.ragView.emptyDocs}
                      </span>
                    </div>
                  ) : (
                    ownDocuments.map((d) => (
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

                {/* The rows are gone from the table but the pages are in the
                    index, and a count that silently dropped thousands of
                    documents would read as data loss. The note used to say
                    "in the panel above"; the panel is a page now, so it
                    carries the way there instead of just naming it. */}
                {docsetPages > 0 && (
                  <p className="panel-desc">
                    {copy.ragView.docsetsElsewhere(docsetPages, docsetCount)}{" "}
                    <button
                      type="button"
                      className="link-btn"
                      onClick={() => setTab("docs")}
                    >
                      {copy.ragView.docsetsOpenBtn}
                    </button>
                  </p>
                )}
              </>
            )}

            {tab === "docs" && (
              <>
                <div className="view-header">
                  <h2 className="view-title">{copy.docsView.title}</h2>
                  <p className="view-subtitle">{copy.docsView.subtitle}</p>
                </div>

                <DevDocsPanel
                  copy={copy}
                  onChanged={refreshAll}
                  onError={(message) => setError(message)}
                />
              </>
            )}

          </div>
        </section>

        {tab === "chat" && (
          <>
            <Composer
              copy={copy}
              composerRef={composerRef}
              input={input}
              setInput={setInput}
              handleSend={handleSend}
              handleStop={handleStop}
              sending={sending}
              useRag={useRag}
              documents={documents}
            />
          </>
        )}
      </main>

      {/* Deleting a conversation destroys writing, and the daemon keeps no
          copy, so this is the one point of no return in the rail. It asks in
          a dialog rather than in the row the way the model menu does: the row
          is 24px tall in a scrolling list, with no space to say what is lost,
          and a mis-click there would be silent. */}
      <Dialog
        open={pendingDelete !== null}
        size="small"
        title={copy.history.confirmTitle}
        closeLabel={copy.history.confirmCancel}
        onClose={() => setPendingDelete(null)}
      >
        <div className="confirm-form">
          <p className="confirm-text">
            {copy.history.confirmBody(pendingDelete?.title ?? "")}
          </p>
          <p className="confirm-note">
            {copy.history.confirmCount(pendingDelete?.message_count ?? 0)}{" "}
            {copy.history.confirmIrreversible}
          </p>
          <div className="confirm-actions">
            <button
              type="button"
              className="action-btn"
              data-autofocus
              onClick={() => setPendingDelete(null)}
            >
              {copy.history.confirmCancel}
            </button>
            {/* data-autofocus goes to Cancel, not Delete: the dialog focuses
                its first focusable, and landing on the destructive button
                turns a reflex Enter into a deletion. */}
            <button
              type="button"
              className="action-btn action-btn-danger"
              onClick={confirmRemoveConversation}
            >
              {copy.history.confirmDelete}
            </button>
          </div>
        </div>
      </Dialog>

      <Dialog
        open={pendingDeleteAll}
        size="small"
        title={copy.history.confirmDeleteAllTitle}
        closeLabel={copy.history.confirmCancel}
        onClose={() => setPendingDeleteAll(false)}
      >
        <div className="confirm-form">
          <p className="confirm-text">
            {copy.history.confirmDeleteAllBody(conversations.length)}
          </p>
          <p className="confirm-note">{copy.history.confirmIrreversible}</p>
          <div className="confirm-actions">
            <button
              type="button"
              className="action-btn"
              data-autofocus
              onClick={() => setPendingDeleteAll(false)}
            >
              {copy.history.confirmCancel}
            </button>
            <button
              type="button"
              className="action-btn action-btn-danger"
              onClick={confirmRemoveAllConversations}
            >
              {copy.history.confirmDelete}
            </button>
          </div>
        </div>
      </Dialog>

      <SettingsDialog
        copy={copy}
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        theme={theme}
        setTheme={setTheme}
        locale={locale}
        setLocale={setLocale}
        status={status}
        geminiKey={geminiKey}
        setGeminiKey={setGeminiKey}
        groqKey={groqKey}
        setGroqKey={setGroqKey}
        openrouterKey={openrouterKey}
        setOpenrouterKey={setOpenrouterKey}
        handleSaveKeys={handleSaveKeys}
        keysFeedback={keysFeedback}
        toolsEnabled={toolsEnabled}
        onToggleTools={handleToggleTools}
        fsRoots={fsRoots}
        onUpdateFsRoots={handleUpdateFsRoots}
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
      />

      {pendingApproval && (
        <Dialog
          open
          title={copy.toolRun.approvalTitle}
          closeLabel={copy.settings.close}
          onClose={() => void resolveApproval(false)}
          size="small"
        >
          <p>{copy.toolRun.approvalBody(pendingApproval.tool)}</p>
          <p className="key-form-note">
            {copy.toolRun.reason}: {pendingApproval.reason}
          </p>
          <div className="key-form-actions">
            <button
              type="button"
              className="action-btn"
              onClick={() => void resolveApproval(false)}
            >
              {copy.toolRun.deny}
            </button>
            <button
              type="button"
              className="action-btn action-btn-primary"
              onClick={() => void resolveApproval(true)}
            >
              {copy.toolRun.allow}
            </button>
          </div>
        </Dialog>
      )}

      <Dialog
        open={loadingModelName !== null}
        size="small"
        dismissible={false}
        title={copy.modelPicker.loadingTitle}
        closeLabel={copy.settings.close}
        onClose={() => {}}
      >
        <div className="confirm-form">
          <p className="confirm-text">
            {download
              ? copy.modelPicker.loadingDownloading(loadingModelName ?? "")
              : copy.modelPicker.loadingMemory(loadingModelName ?? "")}
          </p>
          <div className="model-load-progress">
            {download && (
              <div className="meter-download-label">
                <span>{download.model_id}</span>
                <span>
                  {downloadPct !== null
                    ? `${downloadPct.toFixed(0)}%`
                    : `${(download.downloaded_bytes / 1e9).toFixed(2)} GB`}
                </span>
              </div>
            )}
            <div className="meter-track" aria-busy="true">
              {download ? (
                <div
                  className="meter-fill-download"
                  style={{ width: `${downloadPct ?? 0}%` }}
                />
              ) : (
                <div className="model-load-indeterminate" />
              )}
            </div>
          </div>
          <p className="confirm-note">{copy.modelPicker.loadingHint}</p>
        </div>
      </Dialog>

      <Dialog
        open={noToolsWarningModel !== null}
        size="small"
        title={copy.modelPicker.noToolsTitle}
        closeLabel={copy.settings.close}
        onClose={() => setNoToolsWarningModel(null)}
      >
        <div className="confirm-form">
          <p className="confirm-text">
            {copy.modelPicker.noToolsBody(noToolsWarningModel ?? "")}
          </p>
          <div className="confirm-actions">
            <button
              type="button"
              className="action-btn action-btn-primary"
              data-autofocus
              onClick={() => setNoToolsWarningModel(null)}
            >
              {copy.modelPicker.noToolsOk}
            </button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
