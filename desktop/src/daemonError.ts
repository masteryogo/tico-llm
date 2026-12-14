/**
 * Reading the daemon's error replies.
 *
 * Kept apart from api.ts so it can be compiled and tested on its own: api.ts
 * imports the Tauri runtime, which does not exist under `node --test`.
 */

/**
 * An error the daemon reported, carrying its stable `code`.
 *
 * The daemon answers with `{"detail": {"code", "message"}}`. The code is what
 * the UI translates: the message is written in English on purpose, so showing
 * it put an English sentence inside a Portuguese panel.
 */
export class DaemonError extends Error {
  constructor(
    readonly code: string,
    message: string,
    /**
     * The HTTP status, when there was one. A caller needs it to tell a
     * daemon that refused the request from a daemon too old to know it: a
     * 404 on a route the app relies on means the two are out of step, which
     * is a different problem from anything the body can say.
     */
    readonly status = 0,
  ) {
    super(message);
    this.name = "DaemonError";
  }
}

export async function daemonError(resp: Response): Promise<DaemonError> {
  const raw = await resp.text();
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    const detail = parsed.detail;
    if (detail && typeof detail === "object" && "code" in detail) {
      const d = detail as { code?: unknown; message?: unknown };
      return new DaemonError(
        typeof d.code === "string" ? d.code : "tico_error",
        typeof d.message === "string" ? d.message : raw,
        resp.status,
      );
    }
    // Older daemons, and FastAPI's own validation errors, send a plain string.
    if (typeof detail === "string") {
      return new DaemonError("tico_error", detail, resp.status);
    }
  } catch {
    // Not JSON at all (a proxy page, an empty body): fall through to the text.
  }
  return new DaemonError("tico_error", raw || `HTTP ${resp.status}`, resp.status);
}
