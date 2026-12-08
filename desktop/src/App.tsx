import { useEffect, useRef, useState } from "react";
import {
  api,
  CatalogItem,
  ChatMessage,
  Conversation,
  DAEMON_URL,
  DaemonStatus,
  DocumentRecord,
  RetrievedChunk,
  RoutingMode,
  streamChat,
} from "./api";
import { MarkdownProse } from "./markdown";

type Tab = "chat" | "models" | "rag" | "providers";
type ThemeMode = "light" | "dark";

function readInitialTheme(): ThemeMode {
  if (typeof document !== "undefined") {
    const attr = document.documentElement.getAttribute("data-theme");
    if (attr === "dark" || attr === "light") return attr;
  }
  try {
    const saved = localStorage.getItem("pocketllm-theme");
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

const MODE_LABELS: Record<RoutingMode, string> = {
  local: "Offline local",
  auto: "Automático",
  cloud_free: "Nuvem gratuita",
};

const PROVIDER_LABELS: Record<string, string> = {
  local: "Motor local",
  groq: "Groq",
  gemini: "Google Gemini",
  openrouter: "OpenRouter",
};

function formatProviderName(raw?: string | null): string {
  if (!raw) return "Conectando ao motor";
  return PROVIDER_LABELS[raw] ?? raw;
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

  async function refreshAll() {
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
      setError(
        `O serviço local não respondeu em ${DAEMON_URL}. Inicie o servidor com "pocketllm serve" no terminal.`
      );
    }
  }

  useEffect(() => {
    refreshAll();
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
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("pocketllm-theme", theme);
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
      const conv = await api.createConversation("Nova conversa");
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
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = {
                  ...last,
                  provider: meta.provider,
                  model: meta.model,
                  fallback_used: meta.fallback_used,
                  latency_ms: meta.latency_ms,
                  rag_sources: meta.rag_sources ?? last.rag_sources,
                };
              }
              return copy;
            });
          },
          onToken: (tok) => {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = { ...last, content: last.content + tok };
              }
              return copy;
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
      setRagFeedback("Nota salva no índice local.");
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
      setKeysFeedback("Chaves salvas.");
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
          <h1 className="brand-mark">PocketLLM</h1>
          <div className="rail-top-actions">
            <span className="daemon-indicator" title={DAEMON_URL}>
              <span
                className={`status-dot ${status ? "status-dot-online" : "status-dot-offline"}`}
              />
              {status ? `v${status.version}` : "offline"}
            </span>
            <button
              type="button"
              className="theme-toggle"
              aria-label={theme === "dark" ? "Ativar tema claro" : "Ativar tema escuro"}
              title={theme === "dark" ? "Tema claro" : "Tema escuro"}
              onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? <SunIcon /> : <MoonIcon />}
            </button>
          </div>
        </div>

        <nav className="rail-nav" aria-label="Seções principais">
          <button
            type="button"
            className={`rail-tab ${tab === "chat" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("chat")}
          >
            <span>Conversa</span>
            <span className="rail-count">{conversations.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "models" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("models")}
          >
            <span>Modelos locais</span>
            <span className="rail-count">{chatCatalog.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "rag" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("rag")}
          >
            <span>Documentos</span>
            <span className="rail-count">{documents.length}</span>
          </button>
          <button
            type="button"
            className={`rail-tab ${tab === "providers" ? "rail-tab-active" : ""}`}
            onClick={() => setTab("providers")}
          >
            <span>Provedores</span>
            <span className="rail-count">{configuredCloudCount}/3</span>
          </button>
        </nav>

        <div className="rail-history-wrap">
          <div className="rail-section-bar">
            <span className="rail-section-title">Histórico</span>
            <button type="button" className="new-conv-btn" onClick={createNewConversation}>
              + Nova conversa
            </button>
          </div>

          <div className="history-list">
            {conversations.length === 0 && (
              <div className="history-empty">Nenhuma conversa salva ainda.</div>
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
                  title="Excluir conversa"
                  onClick={() => removeConversation(c.id)}
                >
                  <TrashIcon />
                </button>
              </div>
            ))}
          </div>
        </div>

        <section className="swap-meter" aria-label="Medidor de memória anti-swap">
          <div className="meter-header">
            <span className="meter-title">Memória anti-swap</span>
            <span className="meter-backend">
              {status ? status.hardware.best_backend : "sem leitura"}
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
            title={`Orçamento seguro: ${safeCeiling.toFixed(2)} GB de ${ramTotal.toFixed(2)} GB totais (faixa hachurada reservada ao sistema operacional)`}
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
                : (status?.recommended.model.id ?? "llama-server parado")}
            </span>
            <span>{localReady ? "em memória" : "parado"}</span>
          </div>

          <button
            type="button"
            className={`action-btn ${localReady ? "action-btn-danger" : "action-btn-primary"}`}
            disabled={!status || busyLocal}
            onClick={() => toggleLocalRuntime()}
          >
            {busyLocal
              ? "Preparando motor local..."
              : localReady
                ? "Descarregar da memória"
                : `Carregar ${status?.recommended.model.id ?? "modelo local"}`}
          </button>
        </section>
      </aside>

      <main className="workspace">
        <header className="instrument-bar">
          <div className="route-switch" role="group" aria-label="Modo de roteamento">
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
                  {MODE_LABELS[m]}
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
            {error && (
              <div className="fault-banner" role="alert">
                <span>{error}</span>
                <button type="button" className="action-btn" onClick={refreshAll}>
                  Tentar novamente
                </button>
              </div>
            )}

            {tab === "chat" && (
              <>
                {messages.length === 0 ? (
                  <div className="briefing">
                    <h2 className="briefing-heading">
                      Execução local dimensionada para a memória disponível, com contingência transparente.
                    </h2>
                    <p className="briefing-copy">
                      {status
                        ? `Esta máquina (${status.hardware.cpu_brand}) mantém ${status.hardware.safe_ram_budget_gb.toFixed(1)} GB livres de risco de swap. Cada resposta informa qual motor processou o pedido e o tempo gasto.`
                        : "Conecte o servidor local para inspecionar o orçamento de memória desta máquina e iniciar uma conversa."}
                    </p>

                    <div className="starter-list">
                      <button
                        type="button"
                        className="starter-row"
                        onClick={() =>
                          applyStarterPrompt(
                            "Explique de forma objetiva como a quantização do KV cache evita paginação em disco durante contextos longos."
                          )
                        }
                      >
                        <span>Como a quantização do KV cache evita swap em contextos longos?</span>
                        <span className="starter-tag">{MODE_LABELS[mode]}</span>
                      </button>

                      <button
                        type="button"
                        className="starter-row"
                        onClick={() =>
                          applyStarterPrompt(
                            "Escreva uma função em Python sem dependências externas para buscar trechos relevantes com SQLite FTS5 e ranking BM25."
                          )
                        }
                      >
                        <span>Gerar exemplo de busca local com SQLite FTS5 e BM25 em Python</span>
                        <span className="starter-tag">código</span>
                      </button>

                      <button
                        type="button"
                        className="starter-row"
                        onClick={() =>
                          applyStarterPrompt(
                            "Resuma os pontos principais dos meus documentos locais e cite os trechos usados.",
                            true
                          )
                        }
                      >
                        <span>
                          Resumir documentos indexados com citação dos trechos ({documents.length}{" "}
                          no índice)
                        </span>
                        <span className="starter-tag">RAG local</span>
                      </button>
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
                              {formatProviderName(m.provider)}
                            </span>
                            {m.model && <span className="provenance-mono">{m.model}</span>}
                            {m.latency_ms ? (
                              <span className="provenance-mono">{m.latency_ms.toFixed(0)} ms</span>
                            ) : null}
                            {m.fallback_used && (
                              <span className="fallback-flag">Contingência após limite 429</span>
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
                                        {s.method === "hybrid" ? "BM25 + vetorial" : "BM25"} (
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
                  <h2 className="view-title">Catálogo de modelos locais (GGUF)</h2>
                  <p className="view-subtitle">
                    Dimensionados automaticamente para o orçamento seguro de{" "}
                    {safeCeiling.toFixed(2)} GB desta máquina, ajustando janela de contexto e
                    quantização do KV cache antes da execução.
                  </p>
                </div>

                <div className="ledger">
                  <div className="ledger-head models-columns">
                    <span>Modelo</span>
                    <span>Plano de execução</span>
                    <span>Diagnóstico</span>
                    <span style={{ textAlign: "right" }}>Ação</span>
                  </div>

                  {catalog.map((item) => {
                    const isRunning = localReady && activeLocalModel === item.model.id;
                    const gpuLabel =
                      item.plan.n_gpu_layers >= 999
                        ? "GPU total"
                        : item.plan.n_gpu_layers > 0
                          ? `${item.plan.n_gpu_layers} cam. GPU`
                          : "CPU";

                    return (
                      <div key={item.model.id} className="ledger-row models-columns">
                        <div>
                          <div className="cell-title">
                            {item.model.display_name}
                            {item.recommended && (
                              <span className="tag tag-recommended">Recomendado</span>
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
                            {item.plan.fits_safely ? "Seguro" : "Risco de swap"}
                          </span>
                          <div className="cell-mono-sub">
                            est. {item.plan.estimated_total_gb.toFixed(2)} GB
                          </div>
                        </div>

                        <div className="cell-action">
                          {item.model.role === "embedding" ? (
                            <span className="tag tag-neutral">
                              {item.downloaded ? "Embeddings prontos" : "Sob demanda"}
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
                              {item.downloaded ? "Carregar na memória" : "Baixar e carregar"}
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
                  <h2 className="view-title">Base de documentos locais</h2>
                  <p className="view-subtitle">
                    Indexação em SQLite FTS5 com ranking BM25 em disco local, sem enviar seus
                    arquivos completos nem exigir PyTorch na memória.
                  </p>
                </div>

                <div className="split-panels">
                  <div className="panel-section">
                    <h3 className="panel-heading">Indexar arquivo ou pasta</h3>
                    <p className="panel-desc">
                      Suporta Markdown, texto, código-fonte e PDFs (quando pypdf estiver instalado).
                    </p>
                    <div className="inline-row">
                      <input
                        className="text-field"
                        placeholder="Ex: C:\Users\voce\Documentos\notas"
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
                        placeholder="Termos para testar a recuperação..."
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
                    <h3 className="panel-heading">Salvar nota rápida</h3>
                    <p className="panel-desc">
                      Cole trechos técnicos, atas ou referências direto no índice SQLite.
                    </p>
                    <input
                      className="text-field"
                      placeholder="Título da nota"
                      value={ragNoteTitle}
                      onChange={(e) => setRagNoteTitle(e.target.value)}
                    />
                    <textarea
                      className="text-field"
                      rows={5}
                      placeholder="Conteúdo da nota..."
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
                    <span>Documento</span>
                    <span>Trechos</span>
                    <span>Origem</span>
                    <span>Ação</span>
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
                  <h2 className="view-title">Roteamento híbrido e provedores gratuitos</h2>
                  <p className="view-subtitle">
                    Nos modos Automático e Nuvem gratuita, o roteador alterna entre Groq, Google
                    Gemini e OpenRouter ao receber erro 429, caindo para o motor local se ficar
                    offline.
                  </p>
                </div>

                <div className="ledger">
                  <div className="ledger-head providers-columns">
                    <span>Motor</span>
                    <span>Modelo ativo</span>
                    <span>Estado</span>
                  </div>
                  {status?.providers.map((p) => (
                    <div key={p.name} className="ledger-row providers-columns">
                      <div className="cell-title">{formatProviderName(p.name)}</div>
                      <div className="cell-mono cell-truncate" title={p.model}>
                        {p.model}
                      </div>
                      <div>
                        {p.cooldown_remaining_s > 0 ? (
                          <span className="tag tag-warn">
                            Em pausa ({p.cooldown_remaining_s.toFixed(0)}s)
                          </span>
                        ) : p.available ? (
                          <span className="tag tag-safe">Disponível</span>
                        ) : p.configured ? (
                          <span className="tag tag-neutral">
                            {p.name === "local" ? "Parado" : (p.last_error ?? "Indisponível")}
                          </span>
                        ) : (
                          <span className="tag tag-neutral">Sem chave</span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="panel-section" style={{ maxWidth: 560 }}>
                  <h3 className="panel-heading">Chaves de API gratuitas</h3>
                  <p className="panel-desc">
                    Armazenadas localmente em ~/.pocketllm/config.json. Campos deixados em branco
                    mantêm a chave já salva.
                  </p>

                  <label className="field-group">
                    <span className="field-label">
                      <span>Groq</span>
                      <span className="field-state">
                        {status?.config.groq_configured ? "configurada" : "não configurada"}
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
                      <span>Google Gemini</span>
                      <span className="field-state">
                        {status?.config.gemini_configured ? "configurada" : "não configurada"}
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
                      <span>OpenRouter (modelos :free)</span>
                      <span className="field-state">
                        {status?.config.openrouter_configured ? "configurada" : "não configurada"}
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
                placeholder="Escreva sua pergunta..."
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
                    ? "Consulta ativa sem documentos no índice — adicione arquivos na aba Documentos."
                    : "Enter para enviar, Shift+Enter para nova linha"}
                </span>
                <button
                  type="button"
                  className="action-btn action-btn-primary"
                  disabled={sending || !input.trim()}
                  onClick={handleSend}
                >
                  {sending ? "Gerando..." : "Enviar"}
                </button>
              </div>
            </div>
          </footer>
        )}
      </main>
    </div>
  );
}
