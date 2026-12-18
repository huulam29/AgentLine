// Light or dark (phase 70): follow the system (`prefers-color-scheme`), live. theme.css holds
// both palettes; this only sets `data-theme` on <html>, before the first paint (main.tsx).

export type Theme = "light" | "dark";

/** The theme for the system preference: light only when the system asks for it. */
export function themeFor(prefersLight: boolean): Theme {
  return prefersLight ? "light" : "dark";
}

/** Set the theme now and follow system changes; returns the unsubscribe. */
export function followSystemTheme(root?: HTMLElement): () => void {
  const match = (globalThis as { matchMedia?: (q: string) => MediaQueryList }).matchMedia;
  const el = root ?? (typeof document !== "undefined" ? document.documentElement : undefined);
  if (!match || !el) return () => {};
  const mq = match("(prefers-color-scheme: light)");
  const apply = () => {
    el.dataset.theme = themeFor(mq.matches);
  };
  apply();
  mq.addEventListener?.("change", apply);
  return () => mq.removeEventListener?.("change", apply);
}
