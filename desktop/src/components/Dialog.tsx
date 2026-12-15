import { useCallback, useEffect, useRef, type ReactNode } from "react";
import { CloseIcon } from "../icons";
import { useDismissMenu } from "../useDismissMenu";
import { wrapTarget } from "../focusTrap";

/** Everything a keyboard can land on inside the dialog. */
const FOCUSABLE =
  'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

/**
 * A modal panel: the app's first, so the keyboard contract is built once here
 * rather than re-improvised per dialog.
 *
 * `aria-modal` tells a screen reader that everything behind this is inert. It
 * is a claim, not a mechanism - nothing stops Tab from walking out into the
 * page it just declared unreachable - so the trap below is what makes the
 * claim true.
 *
 * Focus returns to whatever opened the dialog. Without that the focus falls
 * to <body> on close, and someone navigating by keyboard is thrown back to
 * the top of the page with the whole bar to cross again.
 *
 * That restore depends on the opener being focused when the dialog opens,
 * which is NOT automatic: Safari does not focus a button on mouse click, and
 * neither does a programmatic `.click()`. This app runs on WKWebView on
 * macOS, so the opener focuses itself - see the settings button in Sidebar.
 */
export type DialogProps = {
  open: boolean;
  title: string;
  closeLabel: string;
  onClose: () => void;
  children: ReactNode;
  /** `small` is a narrow pop-up for a single field. */
  size?: "small";
  /** When false, hides the close button and ignores Escape / backdrop clicks. */
  dismissible?: boolean;
};

export function Dialog({
  open,
  title,
  closeLabel,
  onClose,
  children,
  size,
  dismissible = true,
}: DialogProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useDismissMenu(open && dismissible, useCallback(() => onClose(), [onClose]), panelRef);

  useEffect(() => {
    if (!open) return;

    openerRef.current = document.activeElement as HTMLElement | null;
    // A dialog built around one field marks it, so the caret lands there
    // instead of on the close button that comes first in the DOM.
    const first =
      panelRef.current?.querySelector<HTMLElement>("[data-autofocus]") ??
      panelRef.current?.querySelector<HTMLElement>(FOCUSABLE);
    (first ?? panelRef.current)?.focus();

    function onTab(e: KeyboardEvent) {
      if (e.key !== "Tab" || !panelRef.current) return;
      const items = [...panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (items.length === 0) return;

      const target = wrapTarget(
        items.indexOf(document.activeElement as HTMLElement),
        items.length,
        e.shiftKey
      );
      if (!target) return;

      e.preventDefault();
      (target === "first" ? items[0] : items[items.length - 1]).focus();
    }

    document.addEventListener("keydown", onTab);
    return () => {
      document.removeEventListener("keydown", onTab);
      // Restoring on cleanup covers both closing and unmounting, which a
      // handler on the close button alone would miss.
      openerRef.current?.focus();
    };
  }, [open]);

  if (!open) return null;

  return (
    <div className="dialog-backdrop">
      <div
        className={size === "small" ? "dialog-panel dialog-panel-small" : "dialog-panel"}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={panelRef}
      >
        <header className="dialog-head">
          <h2 className="dialog-title">{title}</h2>
          {dismissible && (
            <button
              type="button"
              className="dialog-close"
              aria-label={closeLabel}
              title={closeLabel}
              onClick={onClose}
            >
              <CloseIcon />
            </button>
          )}
        </header>

        <div className="dialog-body">{children}</div>
      </div>
    </div>
  );
}
