import { useCallback, useRef, useState } from "react";
import { AutoRouteIcon, ChevronIcon, CloudIcon, OfflineIcon } from "../icons";
import type { RoutingMode } from "../api";
import type { UiCopy } from "../i18n";
import { useDismissMenu } from "../useDismissMenu";

const MODES: RoutingMode[] = ["local", "auto", "cloud_free"];

function ModeIcon({ mode }: { mode: RoutingMode }) {
  if (mode === "local") return <OfflineIcon />;
  if (mode === "auto") return <AutoRouteIcon />;
  return <CloudIcon />;
}

/**
 * Where the answer comes from, as a badge that opens the three choices.
 *
 * The mockup shows only a static `Offline` badge, which states the mode but
 * takes away the ability to change it - a reading, not a control. Three
 * permanent pills, which is what this replaces, had the opposite fault: they
 * spent the width of the bar on a choice most users set once.
 *
 * The badge keeps the mockup's economy and the pills' function. It is
 * `aria-haspopup` rather than a group of radios because what the user sees
 * first is a statement of the current state, and only then a way to change
 * it.
 */
export type RouteBadgeProps = {
  copy: UiCopy;
  mode: RoutingMode;
  changeMode: (next: RoutingMode) => void;
};

export function RouteBadge({ copy, mode, changeMode }: RouteBadgeProps) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  useDismissMenu(open, useCallback(() => setOpen(false), []), wrapRef);

  return (
    <div className="route-badge-wrap" ref={wrapRef}>
      <button
        type="button"
        className={`route-badge route-badge-${mode}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={copy.topbar.routeGroupAria}
        onClick={() => setOpen((v) => !v)}
      >
        <ModeIcon mode={mode} />
        {copy.topbar.modes[mode]}
        <ChevronIcon />
      </button>

      {open && (
        <div className="route-badge-menu" role="menu">
          {MODES.map((m) => (
            <button
              key={m}
              type="button"
              role="menuitemradio"
              aria-checked={m === mode}
              className={`route-badge-row ${m === mode ? "route-badge-row-active" : ""}`}
              onClick={() => {
                setOpen(false);
                changeMode(m);
              }}
            >
              <ModeIcon mode={m} />
              <span>{copy.topbar.modes[m]}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
