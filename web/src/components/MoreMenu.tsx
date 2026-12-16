// The top bar's "More" menu (phase 66): the pages a newcomer doesn't need every day.
import { useEffect, useRef, useState } from "react";
import { MORE_NAV, badgeCount, inMore, moreCount, type Counts } from "../lib/nav";
import { Icon } from "./Icon";

export function MoreMenu({ view, counts }: { view: string; counts: Counts }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const first = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    if (!open) return;
    first.current?.focus();
    const down = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", down, true);
    window.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", down, true);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  const badge = moreCount(counts);
  return (
    <div className="more-menu" ref={box}>
      <button
        type="button"
        className={`more-toggle ${inMore(view) ? "on" : ""}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        More
        {badge > 0 && <span className="nav-badge">{badge}</span>}
        <Icon name="chevronDown" />
      </button>
      {open && (
        <div className="more-list" role="menu" aria-label="More pages">
          {MORE_NAV.map((i, n) => {
            const count = badgeCount(i, counts);
            return (
              <a
                key={i.view}
                ref={n === 0 ? first : undefined}
                role="menuitem"
                href={i.href}
                className={`add-item ${view === i.view ? "on" : ""}`}
                onClick={() => setOpen(false)}
              >
                <span className="add-item-name">
                  {i.title}
                  {count > 0 && <span className="nav-badge">{count}</span>}
                </span>
                <span className="add-item-help">{i.help}</span>
              </a>
            );
          })}
        </div>
      )}
    </div>
  );
}
