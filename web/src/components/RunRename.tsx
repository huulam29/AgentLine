// Naming a run in place (phase 81): the same small form in the run list and the run header.
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { runsChanged } from "../lib/live";

export function RenameForm({ id, title, onDone }: { id: string; title: string; onDone: () => void }) {
  const [text, setText] = useState(title);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);
  const save = async () => {
    if (text.trim() === title.trim()) return onDone();
    setBusy(true);
    try {
      await api.editRun(id, { title: text });
      runsChanged();
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <form
      className="run-rename"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.stopPropagation();
        onDone();
      }}
    >
      <input
        ref={input}
        value={text}
        maxLength={120}
        aria-label="Name of this run"
        placeholder="Leave empty for the automatic name"
        onChange={(e) => setText(e.target.value)}
      />
      <span className="row">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
        <button type="button" onClick={onDone} disabled={busy}>
          Cancel
        </button>
      </span>
      {error && (
        <span className="issue small" role="alert">
          {error}
        </span>
      )}
    </form>
  );
}
