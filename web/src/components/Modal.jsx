import { useEffect, useId, useRef } from "react";
// Styling (modal-overlay / modal / modal-close) lives in theme.css.

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * The shell every dialog in the app shares: backdrop, panel, close button,
 * click-outside and Escape to dismiss.
 *
 * For keyboard and screen-reader users it also does what a dialog must:
 * focus moves into it when it opens, Tab stays inside while it is open, and
 * focus goes back to what opened it when it closes. It is named by its title.
 */
export default function Modal({ open, onClose, className = "", title, children }) {
  const panel = useRef(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return undefined;
    const opener = document.activeElement;
    const focusables = () => [...panel.current.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
    // The first field is better than the close button; with no field, the panel itself.
    const first = focusables().find((el) => !el.classList.contains("modal-close")) || panel.current;
    first.focus();

    const onKey = (e) => {
      if (e.key === "Escape") { onClose?.(); return; }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (!items.length) { e.preventDefault(); return; }
      const [head, tail] = [items[0], items[items.length - 1]];
      if (e.shiftKey && (document.activeElement === head || document.activeElement === panel.current)) { e.preventDefault(); tail.focus(); }
      else if (!e.shiftKey && document.activeElement === tail) { e.preventDefault(); head.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      if (opener instanceof HTMLElement && document.contains(opener)) opener.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="modal-overlay open"
      onClick={(e) => e.target === e.currentTarget && onClose?.()}
      role="presentation"
    >
      <div ref={panel} tabIndex={-1} className={"modal " + className} role="dialog" aria-modal="true"
        aria-labelledby={title ? titleId : undefined} aria-label={title ? undefined : "חלון"}>
        <button className="modal-close" onClick={onClose} aria-label="סגור">
          <span aria-hidden="true">✕</span>
        </button>
        {title && <h3 id={titleId}>{title}</h3>}
        {children}
      </div>
    </div>
  );
}
