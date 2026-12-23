// The keyboard shortcuts window: `?` anywhere, the command palette, or the Help page.
import { useEffect, useRef } from "react";
import { shortcutGroups } from "../lib/help";
import "../styles/help.css";

export function Shortcuts({ mod, onClose }: { mod: string; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    close.current?.focus();
    return () => before?.focus?.();
  }, []);
  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="shortcuts-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
        if (e.key === "Tab") e.preventDefault(); // Close is the only control
      }}
    >
      <div className="modal shortcuts">
        <h2 id="shortcuts-title">Keyboard shortcuts</h2>
        <div className="shortcut-groups">
          {shortcutGroups(mod).map((g) => (
            <section key={g.title}>
              <h3>{g.title}</h3>
              <dl>
                {g.items.map((s) => (
                  <div key={s.does}>
                    <dt>{s.does}</dt>
                    <dd>
                      {s.keys.map((k) => (
                        <kbd key={k}>{k}</kbd>
                      ))}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
        <div className="modal-foot row">
          <button type="button" ref={close} onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
