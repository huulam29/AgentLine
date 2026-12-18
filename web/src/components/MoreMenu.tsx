// The top bar's "More" menu (phase 66): the pages a newcomer doesn't need every day.
// `compact` (phase 70) is the narrow-window version: one "Menu" button with every page, shown
// instead of the nav links and More when the window is too narrow for them (styles.css).
import { useEffect, useRef, useState } from "react";
import { MORE_NAV, PRIMARY_NAV, badgeCount, inMore, menuCount, moreCount, type Counts } from "../lib/nav";
import { Icon } from "./Icon";

export function MoreMenu({ view, counts, compact }: { view: string; counts: Counts; compact?: boolean }) {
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
  const items = compact ? [...PRIMARY_NAV, ...MORE_NAV] : MORE_NAV;
  const badge = compact ? menuCount(counts) : moreCount(counts);
  const current = compact ? items.find((i) => i.view === view)?.title : undefined;
  return (
    <div className={compact ? "more-menu nav-compact" : "more-menu nav-more"} ref={box}>
      <button
        type="button"
        className={`more-toggle ${!compact && inMore(view) ? "on" : ""}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={compact ? `Menu${current ? `, on ${current}` : ""}` : undefined}
        onClick={() => setOpen((o) => !o)}
      >
        {compact && <Icon name="menu" />}
        {compact ? (current ?? "Menu") : "More"}
        {badge > 0 && <span className="nav-badge">{badge}</span>}
        <Icon name="chevronDown" />
      </button>
      {open && (
        <div className="more-list" role="menu" aria-label={compact ? "Pages" : "More pages"}>
          {items.map((i, n) => {
            const count = badgeCount(i, counts);
            return (
              <a
                key={i.view}
                ref={n === 0 ? first : undefined}
                role="menuitem"
                href={i.href}
                aria-current={view === i.view ? "page" : undefined}
                className={`add-item ${view === i.view ? "on" : ""}`}
                onClick={() => setOpen(false)}
              >
                <span className="add-item-name">
                  {i.title}
                  {count > 0 && <span className="nav-badge">{count}</span>}
                </span>
                {i.help && <span className="add-item-help">{i.help}</span>}
              </a>
            );
          })}
        </div>
      )}
    </div>
  );
}
