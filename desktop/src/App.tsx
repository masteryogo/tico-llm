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

type Tab = "chat" | "models" | "rag" | "settings";

const MODE_LABELS: Record<RoutingMode, string> = {
  local: "Offline 100% Local",
  auto: "Automatico",
  cloud_free: "Cloud Free",
};

export default function App() {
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

  // RAG form state
  const [ragPath, setRagPath] = useState("");
  const [ragNoteTitle, setRagNoteTitle] = useState("");
  const [ragNoteText, setRagNoteText] = useState("");
  const [ragQuery, setRagQuery] = useState("");
  const [ragHits, setRagHits] = useState<RetrievedChunk[]>([]);

  // Settings form state
  const [groqKey, setGroqKey] = useState("");
  const [geminiKey, setGeminiKey] = useState("");
  const [openrouterKey, setOpenrouterKey] = useState("");
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement | null>(null);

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
        `Daemon PocketLLM nao encontrado em ${DAEMON_URL}. Execute "pocketllm serve" no terminal.`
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
    const conv = await api.createConversation("Nova conversa");
    setConversations((prev) => [conv, ...prev]);
    setActiveConvId(conv.id);
    setMessages([]);
    setTab("chat");
  }

  async function removeConversation(convId: string) {
    await api.deleteConversation(convId);
    setConversations((prev) => prev.filter((c) => c.id !== convId));
    if (activeConvId === convId) {
      setActiveConvId(null);
      setMessages([]);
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

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || sending) return;

    setSending(true);
    setError(null);
    setInput("");

    let convId = activeConvId;
    if (!convId) {
      try {
        const created = await api.createConversation(trimmed.slice(0, 50));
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
      { role: "assistant", content: "", provider: "roteando...", model: "" },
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
      await api.ingestPath(ragPath.trim(), true);
      setRagPath("");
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
      await refreshAll();
    } catch (e) {
      setError(String(e));
    }
  }

  async function handleSearchRag() {
    if (!ragQuery.trim()) return;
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
      setSavedNotice("Chaves salvas em ~/.pocketllm/config.json");
      setTimeout(() => setSavedNotice(null), 3500);
      await refreshAll();
    } catch (e) {
      setError(String(e));
    }
  }

  const localReady = status?.local_runtime.state === "ready";

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <h1>PocketLLM</h1>
          <span className={`pill ${status ? "ok" : "err"}`}>
            {status ? `v${status.version}` : "offline"}
          </span>
        </div>

        <nav className="nav">
          <button className={tab === "chat" ? "active" : ""} onClick={() => setTab("chat")}>
            Chat
          </button>
          <button className={tab === "models" ? "active" : ""} onClick={() => setTab("models")}>
            Modelos
          </button>
          <button className={tab === "rag" ? "active" : ""} onClick={() => setTab("rag")}>
            RAG ({documents.length})
          </button>
          <button
            className={tab === "settings" ? "active" : ""}
            onClick={() => setTab("settings")}
          >
            Cloud Free
          </button>
        </nav>

        <button className="btn primary" onClick={createNewConversation}>
          + Nova Conversa
        </button>

        <div className="conv-list">
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`conv-item ${activeConvId === c.id ? "active" : ""}`}
              onClick={() => selectConversation(c.id)}
            >
              <span className="conv-title">{c.title}</span>
              <button
                className="icon-btn"
                title="Excluir conversa"
                onClick={(ev) => {
                  ev.stopPropagation();
                  removeConversation(c.id);
                }}
              >
                x
              </button>
            </div>
          ))}
        </div>

        {status && (
          <div className="hw-card">
            <div className="hw-row">
              <span>Tier / Backend</span>
              <strong>
                {status.hardware.tier} / {status.hardware.best_backend}
              </strong>
            </div>
            <div className="hw-row">
              <span>RAM segura</span>
              <strong>
                {status.hardware.safe_ram_budget_gb.toFixed(1)} /{" "}
                {status.hardware.ram_total_gb.toFixed(1)} GB
              </strong>
            </div>
            <div className="hw-row">
              <span>Motor Local</span>
              <strong>
                {localReady
                  ? `${status.local_runtime.model_id} (${status.local_runtime.rss_mb.toFixed(0)} MB)`
                  : status.local_runtime.state}
              </strong>
            </div>
            <button
              className={`btn ${localReady ? "danger" : "primary"}`}
              disabled={busyLocal}
              onClick={() => toggleLocalRuntime()}
            >
              {busyLocal
                ? "Carregando..."
                : localReady
                  ? "Parar Local (Liberar RAM)"
                  : `Iniciar ${status.recommended.model.id}`}
            </button>
          </div>
        )}
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="mode-group">
            {(["local", "auto", "cloud_free"] as RoutingMode[]).map((m) => (
              <button
                key={m}
                className={`mode-btn ${mode === m ? "active" : ""}`}
                onClick={() => changeMode(m)}
              >
                {MODE_LABELS[m]}
              </button>
            ))}
          </div>

          <label className="toggle">
            <input
              type="checkbox"
              checked={useRag}
              onChange={(e) => setUseRag(e.target.checked)}
            />
            Usar RAG local ({documents.length} docs)
          </label>
        </header>

        <section className="content">
          {error && <div className="banner">{error}</div>}

          {tab === "chat" && (
            <>
              {messages.length === 0 && (
                <div className="card">
                  <h2>Pronto para conversar</h2>
                  <p className="muted">
                    Todas as respostas exibem exatamente qual motor respondeu (Local llama-server,
                    Groq, Gemini ou OpenRouter :free) e se houve fallback automatico.
                  </p>
                </div>
              )}

              {messages.map((m, idx) => (
                <div key={idx} className={`msg ${m.role}`}>
                  {m.role === "assistant" && (
                    <div className="engine-badge">
                      <span className={`pill ${m.provider === "local" ? "ok" : "warn"}`}>
                        {m.provider ?? "motor"}
                      </span>
                      {m.model && <span className="pill">{m.model}</span>}
                      {m.fallback_used && <span className="pill warn">fallback</span>}
                      {m.latency_ms ? <span className="pill">{m.latency_ms} ms</span> : null}
                    </div>
                  )}
                  <div>{m.content || (sending ? "..." : "")}</div>
                  {m.rag_sources && m.rag_sources.length > 0 && (
                    <div className="rag-box">
                      <strong>Fontes locais consultadas:</strong>{" "}
                      {m.rag_sources
                        .map((s) => `${s.title} (#${s.chunk_index + 1}, ${s.method})`)
                        .join(" • ")}
                    </div>
                  )}
                </div>
              ))}
              <div ref={endRef} />
            </>
          )}

          {tab === "models" && (
            <div className="grid-2">
              {catalog.map((item) => (
                <div key={item.model.id} className="card">
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <h3>{item.model.display_name}</h3>
                    <span className={`pill ${item.plan.fits_safely ? "ok" : "err"}`}>
                      {item.plan.fits_safely ? "Seguro" : "Risco Swap"}
                    </span>
                  </div>
                  <div className="muted">{item.model.notes}</div>
                  <div className="muted">
                    GGUF: {item.model.size_gb.toFixed(2)} GB • Ctx: {item.plan.ctx_size} • KV:{" "}
                    {item.plan.cache_type_k}/{item.plan.cache_type_v} • GPU layers:{" "}
                    {item.plan.n_gpu_layers}
                  </div>
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <span className="pill">
                      {item.downloaded ? "Baixado" : "Baixar sob demanda"}
                      {item.recommended ? " • Recomendado" : ""}
                    </span>
                    {item.model.role !== "embedding" && (
                      <button
                        className="btn primary"
                        disabled={busyLocal}
                        onClick={() => toggleLocalRuntime(item.model.id)}
                      >
                        Carregar Local
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "rag" && (
            <>
              <div className="card">
                <h2>Indexar Arquivo ou Pasta (SQLite FTS5 BM25)</h2>
                <div className="row">
                  <input
                    className="input"
                    placeholder="Ex: C:\Users\voce\Documentos\notas"
                    value={ragPath}
                    onChange={(e) => setRagPath(e.target.value)}
                  />
                  <button className="btn primary" onClick={handleIngestPath}>
                    Indexar
                  </button>
                </div>
              </div>

              <div className="card">
                <h2>Adicionar Nota Rapida</h2>
                <input
                  className="input"
                  placeholder="Titulo da nota"
                  value={ragNoteTitle}
                  onChange={(e) => setRagNoteTitle(e.target.value)}
                />
                <textarea
                  className="input"
                  rows={4}
                  placeholder="Cole texto, documentacao ou anotacoes..."
                  value={ragNoteText}
                  onChange={(e) => setRagNoteText(e.target.value)}
                />
                <div>
                  <button className="btn primary" onClick={handleIngestNote}>
                    Salvar no Indice Local
                  </button>
                </div>
              </div>

              <div className="card">
                <h2>Testar Busca Local</h2>
                <div className="row">
                  <input
                    className="input"
                    placeholder="Buscar nos documentos indexados..."
                    value={ragQuery}
                    onChange={(e) => setRagQuery(e.target.value)}
                  />
                  <button className="btn" onClick={handleSearchRag}>
                    Buscar
                  </button>
                </div>
                {ragHits.map((h) => (
                  <div key={h.chunk_id} className="hw-card">
                    <strong>
                      {h.title} (trecho {h.chunk_index + 1} • {h.method} • score {h.score})
                    </strong>
                    <div className="muted">{h.content.slice(0, 280)}</div>
                  </div>
                ))}
              </div>

              <div className="card">
                <h2>Documentos Indexados ({documents.length})</h2>
                {documents.length === 0 && (
                  <div className="muted">Nenhum documento indexado ainda.</div>
                )}
                {documents.map((d) => (
                  <div key={d.id} className="row" style={{ justifyContent: "space-between" }}>
                    <div>
                      <strong>{d.title}</strong>{" "}
                      <span className="muted">
                        ({d.chunk_count} trechos) — {d.source}
                      </span>
                    </div>
                    <button
                      className="btn danger"
                      onClick={async () => {
                        await api.deleteDocument(d.id);
                        await refreshAll();
                      }}
                    >
                      Remover
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}

          {tab === "settings" && (
            <>
              <div className="card">
                <h2>Status dos Provedores (Rotacao Automatica em 429)</h2>
                {status?.providers.map((p) => (
                  <div key={p.name} className="row" style={{ justifyContent: "space-between" }}>
                    <div>
                      <strong>{p.name.toUpperCase()}</strong>{" "}
                      <span className="muted">({p.model})</span>
                    </div>
                    <div className="row">
                      {p.cooldown_remaining_s > 0 && (
                        <span className="pill warn">cooldown {p.cooldown_remaining_s}s</span>
                      )}
                      <span className={`pill ${p.available ? "ok" : p.configured ? "warn" : ""}`}>
                        {p.available
                          ? "Disponivel"
                          : p.configured
                            ? p.last_error || "Indisponivel"
                            : "Nao configurado"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="card">
                <h2>Chaves Cloud Free (Orçamento Zero)</h2>
                <p className="muted">
                  Deixe em branco para manter a chave atual. Em modo Automatico, o roteador usa
                  Groq -&gt; Gemini -&gt; OpenRouter (:free) e cai para o LLM local se ficar offline
                  ou bater 429.
                </p>
                <input
                  className="input"
                  type="password"
                  placeholder={`Groq API Key (${status?.config.groq_configured ? "configurada" : "nao configurada"})`}
                  value={groqKey}
                  onChange={(e) => setGroqKey(e.target.value)}
                />
                <input
                  className="input"
                  type="password"
                  placeholder={`Gemini API Key (${status?.config.gemini_configured ? "configurada" : "nao configurada"})`}
                  value={geminiKey}
                  onChange={(e) => setGeminiKey(e.target.value)}
                />
                <input
                  className="input"
                  type="password"
                  placeholder={`OpenRouter API Key (${status?.config.openrouter_configured ? "configurada" : "nao configurada"})`}
                  value={openrouterKey}
                  onChange={(e) => setOpenrouterKey(e.target.value)}
                />
                <div className="row">
                  <button className="btn primary" onClick={handleSaveKeys}>
                    Salvar Chaves
                  </button>
                  {savedNotice && <span className="pill ok">{savedNotice}</span>}
                </div>
              </div>
            </>
          )}
        </section>

        {tab === "chat" && (
          <footer className="composer">
            <textarea
              rows={2}
              placeholder="Digite sua mensagem (Enter envia, Shift+Enter quebra linha)..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />
            <button className="btn primary" disabled={sending || !input.trim()} onClick={handleSend}>
              {sending ? "Enviando..." : "Enviar"}
            </button>
          </footer>
        )}
      </main>
    </div>
  );
}
