import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SearchIcon, TrashIcon } from "../icons";
import {
  DaemonError,
  api,
  type DocsetItem,
  type DocsetJob,
  type InstalledDocset,
} from "../api";
import type { UiCopy } from "../i18n";

/** How often a running job is polled, in ms. */
const POLL_MS = 700;

/** Catalogue rows rendered before the list is cut. */
const MAX_ROWS = 40;

function mb(bytes: number): string {
  return (bytes / 1_000_000).toFixed(bytes < 10_000_000 ? 1 : 0);
}

/**
 * Browse the DevDocs catalogue, index a set, and remove one.
 *
 * This is the only panel in Tico that needs the internet, and it says so
 * rather than failing like the rest: the catalogue is fetched on demand - not
 * on mount - so opening the Documents tab offline costs nothing and raises no
 * error. Whatever is already indexed is listed from the local database and
 * keeps working either way.
 *
 * The 863 published docsets are filtered in the browser from one fetch. That
 * is a ~380 KB payload, far cheaper than a round trip per keystroke, but only
 * MAX_ROWS are rendered: a list of 863 rows is slow to paint and useless to
 * read, and the count line says what the cut left out.
 */
export type DevDocsPanelProps = {
  copy: UiCopy;
  /** Lets the host refresh its own document list after an index or removal. */
  onChanged: () => void;
  onError: (message: string) => void;
};

export function DevDocsPanel({ copy, onChanged, onError }: DevDocsPanelProps) {
  const [catalog, setCatalog] = useState<DocsetItem[] | null>(null);
  const [loading, setLoading] = useState(false);
  // Why the catalogue is missing, which is not always "no internet": a daemon
  // older than this app answers 404 on these routes, and saying "you are
  // offline" there sends the user to debug a network that is working.
  const [fault, setFault] = useState<"offline" | "stale" | null>(null);
  const [query, setQuery] = useState("");
  const [installed, setInstalled] = useState<InstalledDocset[]>([]);
  const [job, setJob] = useState<DocsetJob | null>(null);
  const [busy, setBusy] = useState(false);
  // Distinguishes "no job running" from "the job just finished", which is the
  // only moment the host's document list needs refreshing.
  const wasBusy = useRef(false);

  const refreshInstalled = useCallback(async () => {
    try {
      setInstalled(await api.getInstalledDocsets());
    } catch (e) {
      // Reporting an empty list when the call failed is a lie the user cannot
      // see through: it reads as "nothing indexed" next to docsets that are.
      if (e instanceof DaemonError && e.status === 404) setFault("stale");
    }
  }, []);

  useEffect(() => {
    void refreshInstalled();
  }, [refreshInstalled]);

  // A job outlives this component - it runs in the daemon - so the panel reads
  // whatever is in flight instead of assuming it started it. Polling exists
  // only while something is running: an idle panel makes no requests.
  const poll = useCallback(async () => {
    try {
      const state = await api.getDocsetJob();
      setJob(state.job);
      setBusy(state.busy);
      if (wasBusy.current && !state.busy) {
        await refreshInstalled();
        onChanged();
      }
      wasBusy.current = state.busy;
    } catch {
      // A failed poll is transient; the next one reports the truth.
    }
  }, [refreshInstalled, onChanged]);

  useEffect(() => {
    void poll();
  }, [poll]);

  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(() => void poll(), POLL_MS);
    return () => window.clearInterval(id);
  }, [busy, poll]);

  async function loadCatalog() {
    setLoading(true);
    setFault(null);
    try {
      const res = await api.getDocsetCatalog();
      setCatalog(res.items);
    } catch (e) {
      setFault(e instanceof DaemonError && e.status === 404 ? "stale" : "offline");
      setCatalog(null);
    } finally {
      setLoading(false);
    }
  }

  async function install(slug: string) {
    try {
      setJob(await api.indexDocset(slug));
      // Marking it busy is what starts the polling effect above.
      wasBusy.current = true;
      setBusy(true);
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e));
    }
  }

  async function remove(slug: string) {
    try {
      await api.removeDocset(slug);
      await refreshInstalled();
      setCatalog((prev) =>
        prev?.map((i) => (i.slug === slug ? { ...i, installed: false } : i)) ?? prev
      );
      onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e));
    }
  }

  const installedSlugs = useMemo(
    () => new Set(installed.map((i) => i.slug)),
    [installed]
  );

  const matches = useMemo(() => {
    if (!catalog) return [];
    const q = query.trim().toLowerCase();
    if (!q) return catalog;
    return catalog.filter(
      (i) => i.slug.toLowerCase().includes(q) || i.name.toLowerCase().includes(q)
    );
  }, [catalog, query]);

  return (
    <div className="panel-section">
      <h3 className="panel-heading">
        {copy.docsets.heading}
        <span className="docset-online-tag">{copy.docsets.onlineOnly}</span>
      </h3>
      <p className="panel-desc">{copy.docsets.desc}</p>

      <div className="inline-row">
        <input
          className="text-field"
          placeholder={copy.docsets.searchPlaceholder}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => {
            // Typing is the moment the catalogue is actually wanted.
            if (!catalog && !loading && !fault) void loadCatalog();
          }}
        />
        <button
          type="button"
          className="action-btn"
          onClick={loadCatalog}
          disabled={loading}
          aria-busy={loading}
        >
          <SearchIcon />
          {loading ? copy.docsets.loading : copy.docsets.loadBtn}
        </button>
      </div>

      {fault && (
        <div className="docset-offline">
          <strong>
            {fault === "stale" ? copy.docsets.staleTitle : copy.docsets.offlineTitle}
          </strong>
          <p className="panel-desc">
            {fault === "stale" ? copy.docsets.staleDesc : copy.docsets.offlineDesc}
          </p>
          <button type="button" className="action-btn" onClick={loadCatalog}>
            {copy.docsets.retryBtn}
          </button>
        </div>
      )}

      {job && (busy || job.phase === "error" || job.phase === "done") && (
        <div className={`docset-job docset-job-${job.phase}`}>
          <span className="docset-job-label">
            {job.phase === "downloading" &&
              copy.docsets.downloading(mb(job.downloaded_bytes), mb(job.total_bytes))}
            {job.phase === "indexing" &&
              copy.docsets.indexing(job.entries_done, job.entries_total)}
            {job.phase === "done" && copy.docsets.jobDone(job.slug)}
            {job.phase === "error" && `${copy.docsets.jobError}: ${job.error ?? ""}`}
          </span>
          {busy && (
            <button
              type="button"
              className="action-btn"
              onClick={() => api.cancelDocsetJob().catch(() => undefined)}
            >
              {copy.docsets.cancelBtn}
            </button>
          )}
        </div>
      )}

      {catalog && (
        <>
          <p className="panel-desc">
            {copy.docsets.resultCount(Math.min(matches.length, MAX_ROWS), catalog.length)}
          </p>
          {matches.length === 0 && (
            <p className="panel-desc">{copy.docsets.noResults(query)}</p>
          )}
          <div className="docset-list">
            {matches.slice(0, MAX_ROWS).map((item) => {
              const isInstalled = item.installed || installedSlugs.has(item.slug);
              return (
                <div key={item.slug} className="docset-row">
                  <span className="docset-name">
                    {item.name} {item.version}
                  </span>
                  <span className="docset-size">
                    {copy.docsets.sizeMb(mb(item.db_size))}
                  </span>
                  {isInstalled ? (
                    <span className="docset-tag">{copy.docsets.installedTag}</span>
                  ) : item.too_large ? (
                    <span className="docset-tag docset-tag-warn">
                      {copy.docsets.tooLargeTag}
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="action-btn"
                      disabled={busy}
                      title={busy ? copy.docsets.busyNote : undefined}
                      onClick={() => install(item.slug)}
                    >
                      {copy.docsets.installBtn}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}

      {/* Collapsed by default: this list is the panel's record, not its
          purpose, and an open one pushed the catalogue off the screen. The
          count rides the label so the state is readable while shut. */}
      <details className="docset-disclosure">
        <summary className="docset-summary">
          {copy.docsets.installedHeading(installed.length)}
        </summary>
        {installed.length === 0 ? (
          <p className="panel-desc">{copy.docsets.installedEmpty}</p>
        ) : (
          <div className="docset-list">
            {installed.map((item) => (
              <div key={item.slug} className="docset-row">
                <span className="docset-name">{item.slug}</span>
                <span className="docset-size">
                  {copy.docsets.pagesCount(item.documents)}
                </span>
                <button
                  type="button"
                  className="action-btn action-btn-danger"
                  onClick={() => remove(item.slug)}
                >
                  <TrashIcon />
                  {copy.docsets.removeBtn}
                </button>
              </div>
            ))}
          </div>
        )}
      </details>
    </div>
  );
}
