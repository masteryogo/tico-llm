import { useCallback, useRef, useState } from "react";
import { ChevronIcon, CpuIcon } from "../icons";
import type { CatalogItem } from "../api";
import type { UiCopy } from "../i18n";
import { useDismissMenu } from "../useDismissMenu";

/**
 * Which local model answers, chosen from the bar instead of a settings page.
 *
 * The mockup put the model name beside the wordmark, and that is the right
 * place: on a local runtime the model is not a preference but the identity of
 * the thing you are talking to - a 3B and a 14B give different answers to the
 * same question, and burying that choice two screens away hides the single
 * largest variable in the product.
 *
 * Every row states its size, because picking a model that is not on disk
 * starts a multi-gigabyte download. A menu that hides that turns a click into
 * a surprise, and the surprise lands on a metered connection.
 */
export type ModelSelectorProps = {
  copy: UiCopy;
  catalog: CatalogItem[];
  activeModelId: string | null | undefined;
  recommendedId: string | null;
  localReady: boolean;
  busy: boolean;
  onPick: (modelId?: string) => void;
};

export function ModelSelector({
  copy,
  catalog,
  activeModelId,
  recommendedId,
  localReady,
  busy,
  onPick,
}: ModelSelectorProps) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useDismissMenu(open, useCallback(() => setOpen(false), []), wrapRef);

  const current =
    catalog.find((c) => c.model.id === (activeModelId ?? recommendedId)) ?? null;

  // `display_name` already carries the quantisation - "Qwen 2.5 7B Instruct
  // (Q4_K_M)" - so appending `quant` printed it twice and wrapped every row
  // of the menu onto a second line.
  const label = current ? current.model.display_name : copy.modelPicker.noModel;

  return (
    <div className="model-picker" ref={wrapRef}>
      <button
        type="button"
        className="model-picker-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={copy.modelPicker.ariaLabel}
        disabled={busy || catalog.length === 0}
        onClick={() => setOpen((v) => !v)}
      >
        <CpuIcon />
        <span className="model-picker-name">{label}</span>
        {localReady && <span className="model-picker-dot" aria-hidden="true" />}
        <ChevronIcon />
      </button>

      {open && (
        <div className="model-picker-menu" role="menu">
          <p className="model-picker-heading">{copy.modelPicker.heading}</p>

          {catalog.map((item) => {
            const active = item.model.id === activeModelId;
            return (
              <button
                key={item.model.id}
                type="button"
                role="menuitem"
                className={`model-picker-row ${active ? "model-picker-row-active" : ""}`}
                onClick={() => {
                  setOpen(false);
                  onPick(item.model.id);
                }}
              >
                <span className="model-picker-row-name">
                  {item.model.display_name}
                  {item.recommended && (
                    <span className="model-picker-tag">
                      {copy.modelsView.recommended}
                    </span>
                  )}
                </span>
                <span className="model-picker-row-size">
                  {item.downloaded
                    ? copy.modelPicker.onDisk(item.model.size_gb.toFixed(1))
                    : copy.modelPicker.willDownload(item.model.size_gb.toFixed(1))}
                </span>
              </button>
            );
          })}

          {localReady && (
            <button
              type="button"
              role="menuitem"
              className="model-picker-row model-picker-row-danger"
              onClick={() => {
                setOpen(false);
                onPick();
              }}
            >
              {copy.modelsView.unloadShort}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
