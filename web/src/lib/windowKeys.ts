// The keyboard in windows (.modal-backdrop), for all of them at once: focus goes into the one on
// top and stays there, comes back to what opened it, and Escape presses the button marked
// `data-esc`. Windows that handle a key themselves are left alone.

export const FOCUSABLE =
  "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary";
export const LOSE_TYPED = "Close this window? What you typed in it will be lost.";

const typed = new WeakSet<Element>();
const box = (e: Element | null): Element | null => e?.closest(".modal-backdrop") ?? null;

/** Escape may close this window: nothing was typed in it, or the person says so. */
export function mayClose(inside: Element | null): boolean {
  const w = box(inside);
  return !w || !typed.has(w) || window.confirm(LOSE_TYPED);
}

/** Where Tab goes next, or null when the browser's own choice stays inside. */
export function nextInside<T>(all: T[], current: T | null, back: boolean): T | null {
  if (!all.length) return null;
  const i = current === null ? -1 : all.indexOf(current);
  if (i === -1) return back ? all[all.length - 1] : all[0];
  if (back && i === 0) return all[all.length - 1];
  if (!back && i === all.length - 1) return all[0];
  return null;
}

export function installWindowKeys(): () => void {
  const open = document.getElementsByClassName("modal-backdrop"); // live
  const top = () => (open.length ? (open[open.length - 1] as HTMLElement) : null);
  let seen: HTMLElement | null = null;
  let opener: HTMLElement | null = null; // what had the focus on the page

  const look = new MutationObserver(() => {
    const w = top();
    if (w === seen) return;
    seen = w;
    if (w && !w.contains(document.activeElement)) {
      w.tabIndex = -1;
      w.focus({ preventScroll: true });
    } else if (!w && opener?.isConnected && document.activeElement === document.body) {
      opener.focus({ preventScroll: true });
    }
  });
  look.observe(document.body, { childList: true, subtree: true });

  const onFocus = (e: FocusEvent) => {
    if (e.target instanceof HTMLElement && !box(e.target)) opener = e.target;
  };
  const onInput = (e: Event) => {
    const w = e.target instanceof Element ? box(e.target) : null;
    if (w) typed.add(w);
  };
  const onKey = (e: KeyboardEvent) => {
    const w = top();
    if (!w || e.defaultPrevented || e.isComposing) return;
    const at = document.activeElement;
    if (e.key === "Tab") {
      const all = [...w.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.offsetParent !== null);
      const next = nextInside(all, at instanceof HTMLElement ? at : null, e.shiftKey);
      if (next && !(at !== w && w.contains(at) && !all.includes(at as HTMLElement))) {
        e.preventDefault();
        next.focus();
      }
    } else if (e.key === "Escape") {
      const cancel = w.querySelector<HTMLButtonElement>("[data-esc]:not(:disabled)");
      if (cancel) {
        e.stopPropagation(); // one step back per press
        if (mayClose(w)) cancel.click();
      } else if (!w.contains(at)) {
        // the button that had the focus is gone: let the window hear its own key
        e.stopPropagation();
        w.tabIndex = -1;
        w.focus({ preventScroll: true });
        (w.firstElementChild ?? w).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      }
    }
  };
  document.addEventListener("focusin", onFocus);
  document.addEventListener("input", onInput);
  document.addEventListener("keydown", onKey);
  return () => {
    look.disconnect();
    document.removeEventListener("focusin", onFocus);
    document.removeEventListener("input", onInput);
    document.removeEventListener("keydown", onKey);
  };
}
