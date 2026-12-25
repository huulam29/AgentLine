// Settings > General > Background AI (phase 65; agentline/jobs.py): the daily budget for AI the
// engine runs on its own, the automatic triage / review switches, and the recent jobs.
import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../api";
import { type BackgroundJob, type BackgroundSettings, budgetLine, canCancel, jobLabel, jobStatus, jobsApi } from "../lib/jobs";
import { Status } from "./Icon";

function when(ts: number | null): string {
  return ts ? new Date(ts * 1000).toLocaleString() : "";
}

export function BackgroundAI() {
  const [b, setB] = useState<BackgroundSettings | null>(null);
  const [items, setItems] = useState<BackgroundJob[]>([]);
  const [budget, setBudget] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fail = (e: unknown) => setMsg(e instanceof ApiError ? e.message : String(e));
  const load = useCallback(async () => {
    try {
      const r = await jobsApi.list(30);
      setItems(r.jobs);
      setB(r.background);
      setBudget(String(r.background.daily_budget_usd));
    } catch (e) {
      fail(e);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  const save = async (body: Parameters<typeof jobsApi.save>[0]) => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await jobsApi.save(body);
      setB(r);
      setBudget(String(r.daily_budget_usd));
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const cancel = async (id: string) => {
    setMsg(null);
    try {
      await jobsApi.cancel(id);
      await load();
    } catch (e) {
      fail(e);
    }
  };
  if (!b) return msg ? <p className="issue small">{msg}</p> : null;
  const amount = Number(budget);
  return (
    <section className="background-ai" aria-labelledby="background-ai-title">
      <h3 id="background-ai-title">Background AI</h3>
      <p className="help">
        Agentline can use your Chat's model by itself: to find out why a run failed, to review runs, and to check whether a failed action is safe to repeat. That costs money. These jobs run one at a
        time and stop for the day at this budget; a job that can't run is skipped and says why where its result would
        appear.
      </p>
      <p className="small">{budgetLine(b)}</p>
      {(b.env_off.triage || b.env_off.reviews || b.env_off.advisor) && (
        <p className="small warn">
          Turned off for this engine by environment:{" "}
          {[b.env_off.triage && "AGENTLINE_TRIAGE", b.env_off.reviews && "AGENTLINE_REVIEW", b.env_off.advisor && "AGENTLINE_ADVISOR"]
            .filter(Boolean)
            .join(", ")}
          =off.
        </p>
      )}
      <div className="field">
        <label htmlFor="bg-budget">Daily budget (USD, 0 turns paid background AI off)</label>
        <input
          id="bg-budget"
          className="mono"
          inputMode="decimal"
          value={budget}
          onChange={(e) => setBudget(e.target.value)}
        />
      </div>
      <div className="row">
        <button
          type="button"
          disabled={busy || !Number.isFinite(amount) || amount < 0 || amount === b.daily_budget_usd}
          onClick={() => void save({ daily_budget_usd: amount })}
        >
          Save budget
        </button>
        <button type="button" disabled={busy} aria-pressed={b.triage} onClick={() => void save({ triage: !b.triage })}>
          {b.triage ? "Stop looking into every failure" : "Look into every failure"}
        </button>
        <button type="button" disabled={busy} aria-pressed={b.reviews} onClick={() => void save({ reviews: !b.reviews })}>
          {b.reviews ? "Stop reviewing runs by itself" : "Review runs by itself"}
        </button>
      </div>
      <p className="small muted">
        Failures are {b.triage ? "looked into by themselves" : "looked into only when you ask"}. Runs are {b.reviews ? "reviewed by themselves when they went badly" : "reviewed only when you ask"}, and after you rate
        a result Not good or comment on it.
      </p>
      {msg && <p className="issue small">{msg}</p>}
      <div className="row">
        <h4>Recent jobs</h4>
        <button type="button" onClick={() => void load()}>
          Refresh
        </button>
      </div>
      {items.length === 0 ? (
        <p className="small muted">No background AI jobs yet.</p>
      ) : (
        <ul className="background-jobs">
          {items.map((j) => {
            const st = jobStatus(j);
            return (
              <li key={j.id}>
                <Status s={st.s}>{st.word}</Status> {jobLabel(j)} <span className="mono small">{j.subject}</span>
                {j.cost_usd > 0 && <span className="small"> ${j.cost_usd.toFixed(3)}</span>}
                <span className="small muted"> {when(j.finished_at ?? j.started_at ?? j.created_at)}</span>
                {j.reason && j.status !== "done" && <p className="small">{j.reason}</p>}
                {canCancel(j) && (
                  <button type="button" className="small" onClick={() => void cancel(j.id)}>
                    Cancel
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
