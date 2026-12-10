import { useCallback, useEffect, useRef, useState } from "react";
import { MoreIcon, PowerOffIcon, TrashIcon } from "../icons";
import { UiCopy } from "../i18n";

type RowMenuProps = {
  copy: UiCopy;
  /** Weights (or a partial download) exist on disk, so Delete makes sense. */
  canDelete: boolean;
  /** Formatted size shown on the confirmation ("4.68 GB"). */
  freeLabel: string;
  /** The model is the one loaded in memory. */
  isRunning: boolean;
  busy: boolean;
  onDelete: () => void;
  onUnload: () => void;
};

const MENU_WIDTH = 220;
const MENU_ROOM = 130;

/**
 * Secondary actions of a model row, behind one "More" button. The menu is
 * `position: fixed` because the ledger clips overflow, and it flips upward
 * when the row sits near the bottom of the window.
 */
export function RowMenu({
  copy,
  canDelete,
  freeLabel,
  isRunning,
  busy,
  onDelete,
  onUnload,
}: RowMenuProps) {
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [pos, setPos] = useState<{ top?: number; bottom?: number; left: number }>({ left: 0 });
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const close = useCallback(() => {
    setOpen(false);
    setConfirming(false);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        close();
        buttonRef.current?.focus();
      }
    };
    const onPointer = (e: MouseEvent) => {
      const target = e.target as Node;
      if (menuRef.current?.contains(target) || buttonRef.current?.contains(target)) return;
      close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
    };
  }, [open, close]);

  useEffect(() => {
    if (open) menuRef.current?.querySelector<HTMLElement>("button:not(:disabled)")?.focus();
  }, [open]);

  const toggle = () => {
    if (open) {
      close();
      return;
    }
    const rect = buttonRef.current?.getBoundingClientRect();
    if (rect) {
      const left = Math.max(8, Math.min(rect.right - MENU_WIDTH, window.innerWidth - MENU_WIDTH - 8));
      setPos(
        window.innerHeight - rect.bottom < MENU_ROOM
          ? { bottom: window.innerHeight - rect.top + 6, left }
          : { top: rect.bottom + 6, left },
      );
    }
    setOpen(true);
  };

  const onMenuKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = Array.from(
      menuRef.current?.querySelectorAll<HTMLElement>("button:not(:disabled)") ?? [],
    );
    if (items.length === 0) return;
    const at = items.indexOf(document.activeElement as HTMLElement);
    const next = e.key === "ArrowDown" ? at + 1 : at - 1;
    items[(next + items.length) % items.length].focus();
  };

  if (!canDelete && !isRunning) return null;

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        className="action-btn action-btn-icon"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={copy.modelsView.more}
        title={copy.modelsView.more}
        onClick={toggle}
      >
        <MoreIcon />
      </button>
      {open && (
        <div
          ref={menuRef}
          role="menu"
          className="row-menu"
          style={{ ...pos, width: MENU_WIDTH }}
          onKeyDown={onMenuKey}
        >
          {isRunning && (
            <button
              type="button"
              role="menuitem"
              className="row-menu-item row-menu-item-danger"
              disabled={busy}
              onClick={() => {
                close();
                onUnload();
              }}
            >
              <PowerOffIcon />
              {copy.modelsView.unloadShort}
            </button>
          )}
          {canDelete &&
            (confirming ? (
              <>
                <button
                  type="button"
                  role="menuitem"
                  className="row-menu-item row-menu-item-danger"
                  disabled={busy}
                  onClick={() => {
                    close();
                    onDelete();
                  }}
                >
                  <TrashIcon />
                  {copy.modelsView.confirmDelete(freeLabel)}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="row-menu-item"
                  onClick={() => setConfirming(false)}
                >
                  {copy.modelsView.cancelDelete}
                </button>
              </>
            ) : (
              <button
                type="button"
                role="menuitem"
                className="row-menu-item"
                disabled={busy || isRunning}
                title={isRunning ? copy.modelsView.deleteHint : undefined}
                onClick={() => setConfirming(true)}
              >
                <TrashIcon />
                {copy.modelsView.deleteModel}
              </button>
            ))}
        </div>
      )}
    </>
  );
}
