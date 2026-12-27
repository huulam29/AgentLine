// A button that opens a small list of things to do: arrows move, Escape and a click elsewhere close.
import { useEffect, useRef, useState } from "react";
import { Icon, type IconName } from "./Icon";
import "../styles/results.css";

export interface MenuItem {
  label: string;
  /** small words on the right: a file's ending */
  note?: string;
  title?: string;
  run: () => void;
}

export function Menu({ icon, label, name, items, disabled }: { icon: IconName; label: string; name: string; items: () => MenuItem[]; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const [side, setSide] = useState<"left" | "right">("right"); // the edge of the button it lines up with
  const box = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const buttons = () => [...(box.current?.querySelectorAll<HTMLButtonElement>("[role=menuitem]") ?? [])];
  useEffect(() => {
    if (!open) return;
    buttons()[0]?.focus();
    const away = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);
  const close = () => {
    setOpen(false);
    toggle.current?.focus();
  };
  return (
    <div
      className="save-menu"
      ref={box}
      onKeyDown={(e) => {
        if (!open) return;
        const all = buttons();
        const at = all.indexOf(document.activeElement as HTMLButtonElement);
        if (e.key === "Escape") {
          e.stopPropagation();
          close();
        } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          all[(at + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length]?.focus();
        } else if (e.key === "Tab") setOpen(false);
      }}
    >
      <button ref={toggle} type="button" aria-haspopup="menu" aria-expanded={open} disabled={disabled} onClick={() => {
          const at = toggle.current?.getBoundingClientRect();
          if (at) setSide(at.left + at.right < window.innerWidth ? "left" : "right");
          setOpen((o) => !o);
        }}
      >
        <Icon name={icon} /> {label} <Icon name="chevronDown" />
      </button>
      {open && (
        <div className={`save-list ${side}`} role="menu" aria-label={name}>
          {items().map((c) => (
            <button
              key={c.label}
              type="button"
              role="menuitem"
              tabIndex={-1}
              title={c.title}
              onClick={() => {
                close();
                c.run();
              }}
            >
              <span>{c.label}</span>
              {c.note && <span className="small muted">{c.note}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
