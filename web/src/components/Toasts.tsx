// Short confirmations after an action (lib/live.ts `toast`): bottom of the window, polite live
// region, gone after a few seconds or on Dismiss.
import { useEffect, useState } from "react";
import { TOAST_EVENT, type Toast } from "../lib/live";
import { Icon } from "./Icon";

const SHOW_MS = 5000;

export function Toasts() {
  const [items, setItems] = useState<Toast[]>([]);
  useEffect(() => {
    const on = (e: Event) => {
      const t = (e as CustomEvent<Toast>).detail;
      setItems((xs) => [...xs.slice(-2), t]);
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== t.id)), SHOW_MS);
    };
    window.addEventListener(TOAST_EVENT, on);
    return () => window.removeEventListener(TOAST_EVENT, on);
  }, []);
  return (
    <div className="toasts" role="status" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={`toast toast-${t.tone}`}>
          <Icon name={t.tone === "done" ? "check" : t.tone === "error" ? "alert" : "ban"} />
          <span className="grow">{t.text}</span>
          <button type="button" className="link" onClick={() => setItems((xs) => xs.filter((x) => x.id !== t.id))}>
            Dismiss
          </button>
        </div>
      ))}
    </div>
  );
}
