// Save a result: a small menu with Word, Excel when it has tables, plain text and Markdown
// (lib/exports.ts decides what is offered; api/files.py writes the Word and Excel files).
import { useState } from "react";
import { ApiError, api } from "../api";
import { saveBlob } from "../lib/download";
import { docxBlocks, newEmail, saveChoices, type SaveChoice } from "../lib/exports";
import { toast } from "../lib/live";
import { copyText } from "../lib/clipboard";
import { Menu } from "./Menu";

export function SaveMenu({ name, text, values }: { name: string; text: string; values: unknown[] }) {
  const [busy, setBusy] = useState(false);
  const save = async (c: SaveChoice) => {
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
    const m = newEmail(name, text);
    if (m.copy !== null && !(await copyText(m.copy))) return toast("The text is too long for a new email, and copying it didn't work. Save it as a Word document instead.", "error");
    if (m.copy !== null) toast("The text is copied: paste it into the email.");
    window.location.href = m.href;
  };
  const items = () => [
    ...saveChoices(name, text, values).map((c) => ({ label: c.label, note: `.${c.filename.split(".").pop()}`, run: () => void save(c) })),
    { label: "New email", note: "in your mail app", title: "Opens your own mail app. Nothing is sent until you send it.", run: () => void email() },
  ];
  return <Menu icon="download" label={busy ? "Saving…" : "Save"} name="Save as" items={items} disabled={busy} />;
}
