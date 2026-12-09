import { GaugeIcon } from "../icons";
import type { UiCopy } from "../i18n";
import { classifyFit } from "../memoryFit";

/**
 * The memory budget, compressed to a chip that lives in the top bar.
 *
 * The full meter answers "what is happening to my memory"; this answers the
 * only question a user asks mid-conversation: "am I about to be in trouble".
 * It earns a permanent slot because on a local runtime that is the number
 * separating a working machine from a thrashing one, and a reading that only
 * appears once the damage is done is not a warning.
 *
 * The verdict is carried by colour AND by the title text, never by colour
 * alone - the whole point is legible to someone who cannot distinguish the
 * tight amber from the comfortable foreground.
 */
export type VramChipProps = {
  copy: UiCopy;
  localReady: boolean;
  activeRssGb: number;
  plannedRamGb: number;
  safeCeiling: number;
  hasReading: boolean;
};

export function VramChip({
  copy,
  localReady,
  activeRssGb,
  plannedRamGb,
  safeCeiling,
  hasReading,
}: VramChipProps) {
  const used = localReady ? activeRssGb : plannedRamGb;
  const fit = classifyFit(used, safeCeiling);
  const verdict =
    fit === "over"
      ? copy.meter.overWarning
      : fit === "tight"
        ? copy.meter.tightWarning
        : copy.meter.trackTitle(safeCeiling.toFixed(2), used.toFixed(2));

  return (
    <span
      className={`vram-chip vram-chip-${fit}`}
      title={verdict}
      aria-label={`${copy.meter.title}: ${verdict}`}
    >
      <GaugeIcon />
      {hasReading
        ? copy.meter.chip(used.toFixed(1), safeCeiling.toFixed(1))
        : copy.meter.noReading}
    </span>
  );
}
