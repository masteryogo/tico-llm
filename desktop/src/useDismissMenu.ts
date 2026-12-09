import { useEffect, type RefObject } from "react";

/**
 * Close an open menu on Escape, or on a click outside it.
 *
 * Both are the behaviours a user already expects from every menu on their
 * machine, and a menu that lacks them has to be fought rather than used. The
 * listeners are bound only while the menu is open, so a closed menu costs
 * nothing and several menus never compete for the same event.
 *
 * `mousedown` rather than `click`: a click fires after the press completes,
 * which lets a press that started outside and released inside reopen what it
 * just closed.
 */
export function useDismissMenu(
  open: boolean,
  close: () => void,
  wrapRef: RefObject<HTMLElement | null>
): void {
  useEffect(() => {
    if (!open) return;

    function onDown(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) close();
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") close();
    }

    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, close, wrapRef]);
}
