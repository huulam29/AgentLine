// Save a result: a small menu with Word, Excel when it has tables, plain text and Markdown
// (lib/exports.ts decides what is offered; api/files.py writes the Word and Excel files).
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { saveBlob } from "../lib/download";
import { docxBlocks, newEmail, saveChoices, type SaveChoice } from "../lib/exports";
import { toast } from "../lib/live";
import { copyText } from "../lib/clipboard";
import { Icon } from "./Icon";

export function SaveMenu({ name, text, values }: { name: string; text: string; values: unknown[] }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const items = () => [...(box.current?.querySelectorAll<HTMLButtonElement>("[role=menuitem]") ?? [])];
  useEffect(() => {
    if (!open) return;
    items()[0]?.focus();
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
  const save = async (c: SaveChoice) => {
    close();
    setBusy(true);
    try {
      const blob = c.kind === "docx" ? await api.docx(docxBlocks(text)) : c.kind === "xlsx" ? await api.xlsx(c.tables) : new Blob([c.text], { type: `${c.type};charset=utf-8` });
      await saveBlob(blob, c.filename);
    } catch (e) {
      toast(`Couldn't save the file: ${e instanceof ApiError ? e.message : String((e as Error).message)}`, "error");
    } finally {
      setBusy(false);
    }
  };
  const email = async () => {
    close();
    const m = newEmail(name, text);
    if (m.copy !== null && !(await copyText(m.copy))) return toast("The text is too long for a new email, and copying it didn't work. Save it as a Word document instead.", "error");
    if (m.copy !== null) toast("The text is copied: paste it into the email.");
    window.location.href = m.href;
  };
  return (
    <div
      className="save-menu"
      ref={box}
      onKeyDown={(e) => {
        if (!open) return;
        const all = items();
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
      <button ref={toggle} type="button" aria-haspopup="menu" aria-expanded={open} disabled={busy} onClick={() => setOpen((o) => !o)}>
        <Icon name="download" /> {busy ? "Saving…" : "Save"} <Icon name="chevronDown" />
      </button>
      {open && (
        <div className="save-list" role="menu" aria-label="Save as">
          {saveChoices(name, text, values).map((c) => (
            <button key={c.filename} type="button" role="menuitem" tabIndex={-1} onClick={() => void save(c)}>
              <span>{c.label}</span>
              <span className="small muted">.{c.filename.split(".").pop()}</span>
            </button>
          ))}
          <button type="button" role="menuitem" tabIndex={-1} onClick={() => void email()} title="Opens your own mail app. Nothing is sent until you send it.">
            <span>New email</span>
            <span className="small muted">in your mail app</span>
          </button>
        </div>
      )}
    </div>
  );
}
