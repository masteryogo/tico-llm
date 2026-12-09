import { GaugeIcon, PlayIcon, PowerOffIcon } from "../icons";
import type { DaemonStatus } from "../api";
import type { UiCopy } from "../i18n";
import { classifyFit } from "../memoryFit";

/** A download in flight, as the daemon reports it. */
export type DownloadProgress = {
  model_id: string;
  downloaded_bytes: number;
};

/**
 * Resident memory against the budget, plus the control that loads or frees it.
 *
 * On a local runtime this is the number that separates "works" from "freezes
 * the machine", so it stays on screen permanently rather than appearing in a
 * dialog after the damage is done.
 */
export type VramMeterProps = {
  copy: UiCopy;
  status: DaemonStatus | null;
  localReady: boolean;
  busyLocal: boolean;
  toggleLocalRuntime: () => void;
  activeLocalModel: string | null | undefined;
  activeRssGb: number;
  plannedRamGb: number;
  safeCeiling: number;
  ramTotal: number;
  activeFillPct: number;
  plannedFillPct: number;
  reservePct: number;
  download: DownloadProgress | null;
  downloadPct: number | null;
};

export function VramMeter({
  copy,
  status,
  localReady,
  busyLocal,
  toggleLocalRuntime,
  activeLocalModel,
  activeRssGb,
  plannedRamGb,
  safeCeiling,
  ramTotal,
  activeFillPct,
  plannedFillPct,
  reservePct,
  download,
  downloadPct,
}: VramMeterProps) {
  const fit = classifyFit(localReady ? activeRssGb : plannedRamGb, safeCeiling);

  return (
  <section
      className={`swap-meter swap-meter-${fit} ${busyLocal ? "swap-meter-busy" : ""}`} aria-label={copy.meter.ariaLabel}>
      <div className="meter-header">
        <span className="meter-title">
          <GaugeIcon />
          {copy.meter.title}
        </span>
        <span className="meter-backend">
          {status ? status.hardware.best_backend : copy.meter.noReading}
        </span>
      </div>

      <div className="meter-readout">
        <span className="meter-primary-num">
          {localReady
            ? copy.meter.activeGb(activeRssGb.toFixed(2))
            : status
              ? copy.meter.plannedGb(plannedRamGb.toFixed(2))
              : "0.00 GB"}
        </span>
        <span className="meter-ceiling-num">
          {copy.meter.ceiling(safeCeiling.toFixed(1), ramTotal.toFixed(1))}
        </span>
      </div>

      <div
        className="meter-track"
        title={copy.meter.trackTitle(safeCeiling.toFixed(2), ramTotal.toFixed(2))}
      >
        {localReady ? (
          <div className="meter-fill-active" style={{ width: `${activeFillPct}%` }} />
        ) : (
          <div
            className="meter-fill-planned"
            style={{ width: `${plannedFillPct}%` }}
          />
        )}
        <div className="meter-reserve-zone" style={{ width: `${reservePct}%` }} />
      </div>

      {download && (
        <div className="meter-download">
          <div className="meter-download-label">
            <span>{download.model_id}</span>
            <span>
              {downloadPct !== null
                ? `${downloadPct.toFixed(0)}%`
                : `${(download.downloaded_bytes / 1e9).toFixed(2)} GB`}
            </span>
          </div>
          <div className="meter-track">
            {/* No content-length means no honest percentage: an invented
                bar reads as a stuck one, so show bytes instead. */}
            <div
              className="meter-fill-download"
              style={{ width: `${downloadPct ?? 0}%` }}
            />
          </div>
        </div>
      )}

      {fit !== "comfortable" && (
        <p className="meter-verdict">
          {fit === "over" ? copy.meter.overWarning : copy.meter.tightWarning}
        </p>
      )}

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
        {localReady ? <PowerOffIcon /> : <PlayIcon />}
        {busyLocal
          ? copy.meter.preparing
          : localReady
            ? copy.meter.unload
            : copy.meter.load(status?.recommended.model.id ?? copy.meter.localFallbackName)}
      </button>
    </section>
  );
}
