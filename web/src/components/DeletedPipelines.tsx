// "Recently deleted" at the end of the Pipelines page (spec 026): restore a pipeline, or delete it
// for good. Shown only when there is something in it.
import { useCallback, useEffect, useState } from "react";
import { api, type DeletedPipeline } from "../api";
import { toast } from "../lib/live";
import { formatTime } from "../lib/runs";
import { pipelineTitle } from "../lib/titles";

export function DeletedPipelines({ onChanged }: { onChanged: () => void }) {
  const [rows, setRows] = useState<DeletedPipeline[]>([]);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api
      .deletedPipelines()
      .then((r) => setRows(r.pipelines))
      .catch(() => {}); // the page above already says when the engine is away
  }, []);
  useEffect(load, [load]);
  if (!rows.length) return null;
  const act = async (what: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try {
      await what();
      toast(done);
      onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      load();
      setBusy(false);
    }
  };
  return (
    <details className="deleted-pipelines">
      <summary>Recently deleted ({rows.length})</summary>
      <ul className="schedule-list">
        {rows.map((d) => {
          const title = d.title || pipelineTitle(d.pipeline);
          return (
            <li key={d.id} className="row deleted-row">
              <span className="grow">
                <strong>{title}</strong> <span className="muted small">deleted {formatTime(d.deleted_at)}</span>
              </span>
              <button type="button" disabled={busy} aria-label={`Restore ${title}`} onClick={() => void act(() => api.restorePipeline(d.id), `Restored ${title}.`)}>
                Restore
              </button>
              <button
                type="button"
                className="danger"
                disabled={busy}
                aria-label={`Delete ${title} for good`}
                onClick={() => {
                  if (window.confirm(`Delete ${title} for good? Its steps and instructions are removed from this computer. This can't be undone.`))
                    void act(() => api.purgePipeline(d.id), `Deleted ${title} for good.`);
                }}
              >
                Delete for good
              </button>
            </li>
          );
        })}
      </ul>
    </details>
  );
}
