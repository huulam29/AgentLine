// "Ask for changes" (spec 027; engine: agentline/tryagain.py): from "nearly right" to a new run whose
// AI step gets its last result and the person's words. Under a finished result here; a waiting
// approval has the same as a button (RunResult's GateDecision, the Approvals page).
import { useId, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { againSentence, tryAgainError } from "../lib/result";
import { runsChanged, toast } from "../lib/live";
import type { Changes } from "../types";

/** Sends the words and opens the new run. The message to show when it is refused, else null. */
export async function askForChanges(runId: string, words: string, node?: string, fresh = false): Promise<string | null> {
  try {
    const r = await api.askChanges(runId, words.trim(), node, fresh);
    toast("A new run is making your changes. The earlier one stays as it is.");
    runsChanged();
    window.location.hash = `/runs/${r.run_id}`;
    return null;
  } catch (e) {
    return e instanceof ApiError ? tryAgainError(e.status, e.body, e.message) : String(e);
  }
}

export function AskChanges({ runId, changes }: { runId: string; changes: Changes }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [keep, setKeep] = useState(false);
  const [fresh, setFresh] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const box = useRef<HTMLTextAreaElement>(null);
  if (!open)
    return (
      <button type="button" className="ask-changes-open" onClick={() => setOpen(true)}>
        Ask for changes
      </button>
    );
  const send = async () => {
    if (!text.trim()) {
      setError("Write what should change first.");
      box.current?.focus();
      return;
    }
    setBusy(true);
    try {
      if (keep) await api.addAboutYou(text); // first: the new run reads it too
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setBusy(false);
      return;
    }
    setError(await askForChanges(runId, text, undefined, fresh));
    setBusy(false);
  };
  return (
    <form
      className="try-again ask-changes"
      onSubmit={(e) => {
        e.preventDefault();
        void send();
      }}
    >
      <label htmlFor={id} className="field-name">
        What should change?
      </label>
      <textarea
        id={id}
        ref={box}
        rows={3}
        autoFocus
        value={text}
        placeholder="Shorter, and mention the delivery on Friday"
        aria-describedby={`${id}-help`}
        onChange={(e) => {
          setText(e.target.value);
          setError(null);
        }}
      />
      <p className="help" id={`${id}-help`}>
        The AI changes this result in a new run. This one stays as it is. {againSentence(changes, fresh)}
      </p>
      {!!changes.kept?.length && (
        <label className="ask-keep">
          <input type="checkbox" checked={fresh} onChange={(e) => setFresh(e.target.checked)} /> Do the earlier steps again too, for newer facts
        </label>
      )}
      <label className="ask-keep">
        <input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} /> Remember this for every pipeline
      </label>
      {keep && (
        <p className="help">
          It is added to <a href="#/settings?tab=general">About you and your work</a>, which every AI step reads.
        </p>
      )}
      <div className="row">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Starting…" : "Make the changes"}
        </button>
        <button type="button" className="link" onClick={() => setOpen(false)} disabled={busy}>
          Cancel
        </button>
      </div>
      {error && (
        <p className="small issue" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
