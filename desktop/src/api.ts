import { daemonError } from "./daemonError";

export { DaemonError } from "./daemonError";

export type RoutingMode = "auto" | "local" | "cloud_free";

export interface HardwareProfile {
  os_name: string;
  arch: string;
  cpu_brand: string;
  cpu_cores_physical: number;
  cpu_cores_logical: number;
  has_avx2: boolean;
  ram_total_gb: number;
  ram_available_gb: number;
  best_backend: "cuda" | "vulkan" | "metal" | "cpu";
  dedicated_vram_gb: number;
  safe_ram_budget_gb: number;
  tier: string;
  recommended_threads: number;
}

export interface ModelSpec {
  id: string;
  display_name: string;
  params_b: number;
  quant: string;
  size_gb: number;
  role: "chat" | "code" | "embedding";
  notes: string;
}

export interface ModelRuntimePlan {
  model: ModelSpec;
  fits_safely: boolean;
  ctx_size: number;
  cache_type_k: string;
  cache_type_v: string;
  n_gpu_layers: number;
  threads: number;
  estimated_kv_gb: number;
  estimated_total_gb: number;
  estimated_vram_gb: number;
  estimated_ram_gb: number;
  reason: string;
  warnings: string[];
}

/**
 * A model download the daemon is running.
 *
 * startLocal() blocks for the whole download - gigabytes on a first run - and
 * reports nothing until it returns. /api/status stays readable throughout,
 * because it never takes the runtime lock, so polling it is the only way to
 * see the work while it happens.
 */
export interface DownloadProgress {
  model_id: string;
  downloaded_bytes: number;
  total_bytes: number;
}

export interface RuntimeStatus {
  state: "stopped" | "starting" | "ready" | "error";
  /** Present only while weights are being fetched. */
  download: DownloadProgress | null;
  model_id: string | null;
  model_name: string | null;
  pid: number | null;
  rss_mb: number;
  uptime_s: number;
  error: string | null;
  /** Whether the loaded model's chat template declares tools. */
  supports_tools?: boolean | null;
}

export interface ProviderStatus {
  name: "local" | "groq" | "gemini" | "openrouter";
  configured: boolean;
  available: boolean;
  model: string;
  cooldown_remaining_s: number;
  last_error: string | null;
}

export interface PublicConfig {
  routing_mode: RoutingMode;
  default_local_model: string | null;
  prefer_coding: boolean;
  enable_embeddings: boolean;
  groq_configured: boolean;
  gemini_configured: boolean;
  openrouter_configured: boolean;
  groq_model: string;
  gemini_model: string;
  openrouter_model: string;
  tools_enabled: boolean;
  tool_fs_roots: string | null;
  /**
   * The same roots, already split by the daemon. The raw string is joined with
   * the platform's path separator, which this layer has no way to know, so the
   * list is what the UI reads and writes.
   */
  tool_fs_roots_list: string[];
  tool_max_iterations: number;
  tool_overrides: Record<string, "allow" | "ask" | "deny">;
  mcp_servers: McpServerView[];
}

export interface McpServerView {
  name: string;
  command: string;
  args: string[];
  enabled: boolean;
  /** Only the keys of the server's env are exposed; values never leave the daemon. */
  env_keys: string[];
}

export interface ToolStep {
  tool: string;
  arguments_keys: string[];
  access: "read" | "write" | "exec";
  permission: "allow" | "ask" | "deny";
  executed: boolean;
  reason: string;
  is_error: boolean;
  content_preview: string;
}

export interface ToolInfo {
  name: string;
  raw_name: string;
  provider: string;
  description: string;
  access: "read" | "write" | "exec";
  /** What happens when the model calls it: the override if set, else the default for its access. */
  permission: "allow" | "ask" | "deny";
  overridden: boolean;
}

export interface ToolsListing {
  enabled: boolean;
  tools: ToolInfo[];
  /** The saved per-tool choices; the whole map must be sent back on a change. */
  overrides: Record<string, "allow" | "ask" | "deny">;
  /** Providers that failed to list their tools, by provider name. */
  errors: Record<string, string>;
  /**
   * Whether the loaded model's chat template declares tools. `false` means the
   * tool list below is handed to the model and silently dropped: it answers
   * from memory and sounds just as sure. `null` when no model is loaded or the
   * question could not be answered.
   */
  model_supports_tools?: boolean | null;
  /** The model the answer above refers to. */
  model_id?: string | null;
}

export interface ToolApproval {
  id: string;
  tool: string;
  access: "read" | "write" | "exec";
  reason: string;
  arguments_keys: string[];
}

export interface DaemonStatus {
  version: string;
  hardware: HardwareProfile;
  recommended: ModelRuntimePlan;
  local_runtime: RuntimeStatus;
  providers: ProviderStatus[];
  config: PublicConfig;
  stats: {
    documents: number;
    conversations: number;
  };
}

export interface CatalogItem {
  model: ModelSpec;
  plan: ModelRuntimePlan;
  downloaded: boolean;
  /** Real bytes on disk, counting an interrupted download's .part. */
  disk_bytes: number;
  recommended: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ChatMessage {
  id?: number;
  role: "user" | "assistant" | "system";
  content: string;
  provider?: string | null;
  model?: string | null;
  fallback_used?: boolean;
  latency_ms?: number | null;
  rag_sources?: RetrievedChunk[];
  tool_steps?: ToolStep[];
  thinking?: string;
}

export interface DocumentRecord {
  id: number;
  source: string;
  title: string;
  chunk_count: number;
  created_at: string;
}

export interface RetrievedChunk {
  chunk_id: number;
  title: string;
  source: string;
  chunk_index: number;
  content: string;
  score: number;
  method: "bm25" | "hybrid";
}

/** One documentation set as the DevDocs catalogue publishes it. */
export interface DocsetItem {
  slug: string;
  name: string;
  version: string;
  release: string;
  /** Size of the download, used to warn before a 100 MB fetch. */
  db_size: number;
  /** Licence line DevDocs asks to be shown with the content. */
  attribution: string;
  installed: boolean;
  /** Over the daemon's ceiling, so the daemon would refuse it. */
  too_large: boolean;
}

export interface InstalledDocset {
  slug: string;
  documents: number;
  chunks: number;
}

/** Progress of the single indexing job the daemon runs at a time. */
export interface DocsetJob {
  slug: string;
  label: string;
  phase: "downloading" | "indexing" | "done" | "error" | "cancelled";
  downloaded_bytes: number;
  total_bytes: number;
  entries_done: number;
  entries_total: number;
  error: string | null;
  started_at: number;
  finished_at: number | null;
}

/** How the shell resolved the daemon, and whether it is usable. */
export interface Bootstrap {
  url: string;
  ready: boolean;
  managed: boolean;
  auth_required: boolean;
  /** Stable cause for a failure, or null when the daemon is ready. */
  problem:
    "port_in_use" | "remote_unreachable" | "not_installed" | "startup_failed" | null;
  detail: string | null;
}

const FALLBACK_URL = import.meta.env.VITE_TICO_URL ?? "http://127.0.0.1:8000";

let daemonUrl = FALLBACK_URL;
let authToken: string | null = null;
let insideShell = false;

/** Whether the Tauri shell is present, and so whether native dialogs exist. */
export function hasNativePicker(): boolean {
  return insideShell;
}

/**
 * Open the system folder picker; `null` when the user cancels or when there is
 * no shell to ask. Callers treat both the same way: leave the field alone.
 */
export async function pickFolder(title: string): Promise<string | null> {
  if (!insideShell) return null;
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    return (await invoke<string | null>("pick_folder", { title })) ?? null;
  } catch {
    return null;
  }
}

/**
 * Ask the Rust shell where the daemon is and which token to present.
 *
 * The shell is the only layer that knows this: it resolved TICO_URL,
 * proved the listener is really Tico, and read the token file. Outside
 * Tauri (plain `vite dev` in a browser) `invoke` is unavailable, so the build
 * time env var remains as a fallback.
 */
export async function initDaemonConnection(): Promise<Bootstrap> {
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    const report = await invoke<Bootstrap>("daemon_bootstrap");
    daemonUrl = report.url;
    authToken = await invoke<string | null>("daemon_token");
    // Reaching this line proves the shell is there, which is the only way to
    // know whether native commands such as the folder picker can be offered.
    insideShell = true;
    return report;
  } catch {
    insideShell = false;
    daemonUrl = FALLBACK_URL;
    authToken = null;
    return {
      url: FALLBACK_URL,
      ready: true,
      managed: false,
      auth_required: false,
      problem: null,
      detail: null,
    };
  }
}

export function getDaemonUrl(): string {
  return daemonUrl;
}

function authHeaders(): Record<string, string> {
  return authToken ? { Authorization: `Bearer ${authToken}` } : {};
}

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${daemonUrl}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    throw await daemonError(resp);
  }
  return (await resp.json()) as T;
}

export const api = {
  getStatus: () => jsonFetch<DaemonStatus>("/api/status"),
  getCatalog: () =>
    jsonFetch<{ recommended_id: string; items: CatalogItem[] }>("/api/catalog"),
  startLocal: (model_id?: string | null, auto_download = true) =>
    jsonFetch<RuntimeStatus>("/api/local/start", {
      method: "POST",
      body: JSON.stringify({ model_id: model_id ?? null, auto_download }),
    }),
  stopLocal: () => jsonFetch<RuntimeStatus>("/api/local/stop", { method: "POST" }),
  deleteModel: (model_id: string) =>
    jsonFetch<{ model_id: string; freed_bytes: number }>(
      `/api/local/models/${encodeURIComponent(model_id)}`,
      { method: "DELETE" },
    ),
  updateConfig: (patch: Record<string, unknown>) =>
    jsonFetch<PublicConfig>("/api/config", {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  getTools: () => jsonFetch<ToolsListing>("/api/tools"),
  resolveToolApproval: (id: string, approved: boolean) =>
    jsonFetch<{ approval_id: string; approved: boolean }>(
      `/v1/tool_approvals/${encodeURIComponent(id)}`,
      { method: "POST", body: JSON.stringify({ approved }) },
    ),
  listConversations: () => jsonFetch<Conversation[]>("/api/conversations"),
  createConversation: (title = "Nova conversa") =>
    jsonFetch<Conversation>("/api/conversations", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  getMessages: (conversationId: string) =>
    jsonFetch<ChatMessage[]>(`/api/conversations/${conversationId}/messages`),
  deleteConversation: (conversationId: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/conversations/${conversationId}`, {
      method: "DELETE",
    }),
  deleteAllConversations: () =>
    jsonFetch<{ deleted: number }>("/api/conversations", {
      method: "DELETE",
    }),
  listDocuments: () => jsonFetch<DocumentRecord[]>("/api/rag/documents"),
  ingestPath: (path: string, recursive = true) =>
    jsonFetch<{ ingested: number }>("/api/rag/ingest/path", {
      method: "POST",
      body: JSON.stringify({ path, recursive }),
    }),
  ingestText: (title: string, source: string, text: string) =>
    jsonFetch("/api/rag/ingest/text", {
      method: "POST",
      body: JSON.stringify({ title, source, text }),
    }),
  deleteDocument: (id: number) =>
    jsonFetch<{ deleted: boolean }>(`/api/rag/documents/${id}`, {
      method: "DELETE",
    }),
  /**
   * The DevDocs catalogue. The one call here that needs the internet: it
   * throws a DaemonError with code "devdocs_offline" when the daemon cannot
   * reach devdocs.io, which the caller shows as such.
   */
  getDocsetCatalog: () =>
    jsonFetch<{ items: DocsetItem[]; max_db_bytes: number }>("/api/devdocs/catalog"),
  getInstalledDocsets: () => jsonFetch<InstalledDocset[]>("/api/devdocs/installed"),
  getDocsetJob: () =>
    jsonFetch<{ job: DocsetJob | null; busy: boolean }>("/api/devdocs/job"),
  indexDocset: (slug: string) =>
    jsonFetch<DocsetJob>("/api/devdocs/index", {
      method: "POST",
      body: JSON.stringify({ slug }),
    }),
  cancelDocsetJob: () =>
    jsonFetch<{ cancelled: boolean }>("/api/devdocs/cancel", { method: "POST" }),
  removeDocset: (slug: string) =>
    jsonFetch<{ slug: string; removed: number }>(
      `/api/devdocs/${encodeURIComponent(slug)}`,
      { method: "DELETE" },
    ),
  searchRag: (query: string, top_k = 5) =>
    jsonFetch<RetrievedChunk[]>("/api/rag/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k }),
    }),
};

import { PacedEmitter } from "./streamPacing";

/** True when a rejection came from an AbortController, not from the daemon. */
export function isAbort(err: unknown): boolean {
  return err instanceof DOMException
    ? err.name === "AbortError"
    : (err as { name?: string } | null)?.name === "AbortError";
}

export interface StreamMeta {
  provider: string;
  model: string;
  fallback_used: boolean;
  latency_ms?: number;
  rag_sources?: RetrievedChunk[];
}

export async function streamChat(
  params: {
    messages: { role: string; content: string }[];
    mode: RoutingMode;
    use_rag: boolean;
    conversation_id: string | null;
    model?: string;
    /** Run the server-side tool loop (requires tools_enabled in config). */
    use_tools?: boolean;
    /** Ask for interactive approval of write/exec tools instead of denying. */
    interactive?: boolean;
    /**
     * UI locale ("pt-BR", "en"). Declaring it makes the model answer in that
     * language instead of drifting to English after an English tool result.
     */
    language?: string;
    /**
     * Aborts the request and the body reader. The daemon notices the closed
     * body and runs the cleanup in _stream_tool_loop's finally, so no extra
     * cancel endpoint is needed.
     */
    signal?: AbortSignal;
  },
  callbacks: {
    onMeta: (meta: StreamMeta) => void;
    /**
     * Receives blocks of text, not single tokens: a CPU-bound model emits a
     * few tokens per second, and one fragment per repaint reads as stuttering.
     * See streamPacing.ts.
     */
    onToken: (token: string) => void;
    /** Receives thinking/reasoning tokens separated from visible content. */
    onThinking?: (token: string) => void;
    /** True while a block is being held, so the caller can show a `...`. */
    onHolding?: (holding: boolean) => void;
    /** A tool call happened (streaming tool loop). */
    onToolStep?: (step: ToolStep) => void;
    /** A write/exec tool is waiting for the user to allow or deny it. */
    onToolApproval?: (approval: ToolApproval) => void;
  }
): Promise<void> {
  const resp = await fetch(`${daemonUrl}/v1/chat/completions`, {
    method: "POST",
    signal: params.signal,
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({
      model: params.model ?? "auto",
      messages: params.messages,
      mode: params.mode,
      use_rag: params.use_rag,
      conversation_id: params.conversation_id,
      stream: true,
      use_tools: params.use_tools ?? false,
      interactive: params.interactive ?? false,
      language: params.language ?? null,
    }),
  });

  if (!resp.ok) {
    const err = await resp.text();
    throw new Error(err || `HTTP ${resp.status}`);
  }

  const baseMeta: StreamMeta = {
    provider: resp.headers.get("X-Tico-Provider") ?? "",
    model: resp.headers.get("X-Tico-Model") ?? "auto",
    fallback_used: resp.headers.get("X-Tico-Fallback") === "true",
  };
  callbacks.onMeta(baseMeta);

  const reader = resp.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder();
  let buffer = "";

  const pacer = new PacedEmitter();
  const paint = (text: string) => {
    if (text) callbacks.onToken(text);
  };
  // feed() only runs when a token arrives, so a stream that goes quiet would
  // leave its last block invisible until the connection closed. This interval
  // also drives the holding indicator: without it, the deliberate wait between
  // blocks is indistinguishable from a hang.
  const ticker = setInterval(() => {
    const overdue = pacer.due();
    if (overdue) paint(overdue);
    callbacks.onHolding?.(pacer.holding);
  }, 120);

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";

      for (const part of parts) {
        const line = part.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        const raw = line.slice(6).trim();
        if (raw === "[DONE]") return;
        let parsed: Record<string, unknown>;
        try {
          parsed = JSON.parse(raw) as Record<string, unknown>;
        } catch {
          // Ignore non-JSON keepalive lines
          continue;
        }
        if (parsed.error && typeof parsed.error === "object") {
          const errObj = parsed.error as { message?: unknown };
          const msg =
            typeof errObj.message === "string" && errObj.message.trim()
              ? errObj.message
              : "Stream error";
          throw new Error(msg);
        }
        if (parsed.tico_tool_step) {
          callbacks.onToolStep?.(parsed.tico_tool_step as ToolStep);
          continue;
        }
        if (parsed.tico_tool_approval) {
          callbacks.onToolApproval?.(parsed.tico_tool_approval as ToolApproval);
          continue;
        }
        const ticoMeta = parsed.tico as Partial<StreamMeta> | undefined;
        const ragSources = parsed.rag_sources as RetrievedChunk[] | undefined;
        if (ticoMeta || ragSources) {
          callbacks.onMeta({
            provider: ticoMeta?.provider ?? baseMeta.provider,
            model: ticoMeta?.model ?? baseMeta.model,
            fallback_used: ticoMeta?.fallback_used ?? baseMeta.fallback_used,
            latency_ms: ticoMeta?.latency_ms,
            rag_sources: ragSources,
          });
        }
        const choices = parsed.choices as
          | Array<{ delta?: { content?: unknown; reasoning_content?: unknown } }>
          | undefined;
        const delta = choices?.[0]?.delta;
        const thought = delta?.reasoning_content;
        if (typeof thought === "string" && thought.length > 0) {
          callbacks.onThinking?.(thought);
        }
        const token = delta?.content;
        if (typeof token === "string" && token.length > 0) {
          paint(pacer.feed(token) ?? "");
        }
      }
    }
  } catch (err) {
    // An abort is the user stopping the answer, not a failure: the text held
    // by the pacer is still flushed below, so the partial reply stays on screen.
    if (!isAbort(err)) throw err;
    await reader.cancel().catch(() => {});
  } finally {
    clearInterval(ticker);
    // The tail of a response only ever reaches the caller through flush();
    // without it the last partial block is silently dropped.
    paint(pacer.flush());
    callbacks.onHolding?.(false);
  }
}
