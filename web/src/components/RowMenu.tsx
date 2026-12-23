// The "…" button of a row or a card, with what can be done to it.
import { useEffect, useRef, useState } from "react";
import { Icon, type IconName } from "./Icon";
import "../styles/runs.css";

export interface MenuItem {
  icon: IconName;
  label: string;
  pick: () => void;
  off?: boolean;
}

export function RowMenu({
  title,
  what,
  items,
  note,
}: {
  /** what the menu is about: "Weekly update" */
  title: string;
  /** what it offers: "Rename or archive" */
  what: string;
  items: MenuItem[];
  /** why something is off */
  note?: string | null;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    const down = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", down, true);
    return () => document.removeEventListener("pointerdown", down, true);
  }, [open]);
  const close = () => {
    setOpen(false);
    toggle.current?.focus();
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      return close();
    }
    if (e.key === "Tab") return setOpen(false);
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = [...(box.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])];
    const i = items.indexOf(document.activeElement as HTMLElement);
    items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
  };
  const pick = (fn: () => void) => () => {
    close();
    fn();
  };
  return (
    <span className="run-menu" ref={box} onKeyDown={open ? keys : undefined}>
      <button
        type="button"
        ref={toggle}
        className="icon-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`${what} ${title}`}
        title={what}
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="more" />
      </button>
      {open && (
        <span className="run-menu-list" role="menu" aria-label={title}>
          {items.map((i) => (
            <button key={i.label} type="button" role="menuitem" aria-disabled={i.off || undefined} onClick={i.off ? undefined : pick(i.pick)}>
              <Icon name={i.icon} /> {i.label}
            </button>
          ))}
          {note && <span className="run-menu-note small muted">{note}</span>}
        </span>
      )}
    </span>
  );
}
