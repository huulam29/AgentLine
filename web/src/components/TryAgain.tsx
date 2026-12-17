// "Try again with this feedback" on a rejected run (phase 72; engine: agentline/tryagain.py):
// starts a NEW run with the same input plus the feedback, which the pipeline's prompts read as
// {{payload.feedback}}. The old run stays as it was.
import { useState } from "react";
import { ApiError, api } from "../api";
import { runsChanged, toast } from "../lib/live";
import { tryAgainError } from "../lib/result";

export function TryAgain({ runId, reason, runLabel }: { runId: string; reason: string; runLabel: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(reason);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.tryAgain(runId, text.trim() ? text.trim() : undefined);
      toast(`Started a new run of ${runLabel.replace(/ #\d+$/, "")} with your feedback.`);
      runsChanged();
      window.location.hash = `/runs/${r.run_id}`;
    } catch (e) {
      setError(e instanceof ApiError ? tryAgainError(e.status, e.body, e.message) : String(e));
      setBusy(false);
    }
  };
  if (!open) {
    return (
      <button type="button" className="primary" onClick={() => setOpen(true)}>
        Try again with this feedback
      </button>
    );
  }
  return (
    <form
      className="try-again"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <label htmlFor={`try-again-${runId}`} className="field-name">
        Feedback for the AI step
      </label>
      <textarea id={`try-again-${runId}`} rows={3} value={text} onChange={(e) => setText(e.target.value)} aria-describedby={`try-again-help-${runId}`} />
      <p className="help" id={`try-again-help-${runId}`}>
        A new run starts with the same input and this feedback. This run stays as it is.
      </p>
      <div className="row">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Starting…" : "Start a new run"}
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
