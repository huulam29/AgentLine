// Gates waiting for a person (GET /api/approvals): approve or reject with a reason, and the
// recent decisions (GET /api/approvals/history): who approved or rejected what, and why.
// `#/approvals?reject=<execution>` (Reject… on a notification) focuses that gate's reason box.
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api, type Approval, type ApprovalDecision } from "../api";
import { ago, decisionDetail, pipelineTitle, promptHasMore, promptSummary } from "../lib/approvals";
import { decisionToast, onRunsChanged, runsChanged, statusAfter, toast } from "../lib/live";
import { loadAllRuns } from "../lib/runNames";
import { formatTime } from "../lib/runs";
import { runNumbers } from "../lib/words";
import type { Run } from "../types";
import { Icon, Status } from "./Icon";
import { Markdown } from "./Markdown";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

export function Approvals({ onChanged }: { onChanged?: () => void }) {
  const [items, setItems] = useState<Approval[] | null>(null);
  const [history, setHistory] = useState<ApprovalDecision[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [comments, setComments] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [gone, setGone] = useState<Set<string>>(new Set()); // decided here: hidden at once
  const rejecting = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("reject");
  const focusRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    focusRef.current?.focus();
  }, [items === null, rejecting]);
  const load = () =>
    Promise.all([api.approvals(), api.approvalHistory(10).catch(() => [] as ApprovalDecision[]), loadAllRuns().catch(() => null)])
      .then(([a, h, r]) => {
        setItems(a);
        setHistory(h);
        if (r) setRuns(r);
        setGone(new Set());
      })
      .catch((e) => setError(errText(e)));
  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 4000);
    const off = onRunsChanged(() => void load());
    return () => {
      clearInterval(t);
      off();
    };
  }, []);
  const numbers = useMemo(() => runNumbers(runs), [runs]);
  const label = (pipeline: string | null, runId: string | null) => {
    const n = runId ? numbers.get(runId) : undefined;
    return `${pipelineTitle(pipeline)}${n ? ` #${n}` : ""}`;
  };
  const decide = async (a: Approval, approve: boolean) => {
    setBusy(a.execution_id);
    setError(null);
    try {
      await (approve ? api.approve : api.reject)(a.run_id, a.node_id, (comments[a.execution_id] ?? "").trim());
      setGone((g) => new Set(g).add(a.execution_id));
      const after = approve ? await statusAfter(() => api.run(a.run_id)) : null;
      toast(decisionToast(approve, label(a.pipeline, a.run_id), undefined, after), approve ? "done" : "neutral");
      onChanged?.();
      runsChanged();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(null);
    }
  };
  const waiting = (items ?? []).filter((a) => !gone.has(a.execution_id));
  return (
    <div className="page">
      <div className="toolbar">
        <strong>Approvals</strong>
        <span className="muted small">runs waiting for your OK</span>
      </div>
      <div className="page-body approvals">
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        {items === null ? (
          <p className="muted">Loading…</p>
        ) : waiting.length === 0 ? (
          <div className="empty-state">
            <h2>Nothing is waiting for you</h2>
            <p className="muted">When a run reaches an approval step it stops here until you approve or reject it.</p>
            <a className="button-link" href="#/runs/new">
              Start a run
            </a>
          </div>
        ) : (
          waiting.map((a) => (
            <ApprovalCard
              key={a.execution_id}
              a={a}
              title={label(a.pipeline, a.run_id)}
              focus={a.execution_id === rejecting}
              focusRef={focusRef}
              comment={comments[a.execution_id] ?? ""}
              onComment={(v) => setComments({ ...comments, [a.execution_id]: v })}
              busy={busy}
              onDecide={(approve) => void decide(a, approve)}
            />
          ))
        )}
        {history.length > 0 && (
          <section className="approval-history" aria-labelledby="approval-history-title">
            <h3 id="approval-history-title">Recent decisions</h3>
            <ul>
              {history.map((d, i) => (
                <li key={`${d.run_id}-${d.at}-${i}`}>
                  <Status s={d.decision === "approved" ? "done" : "rejected"}>
                    {d.decision === "approved" ? "Approved" : "Rejected"}
                  </Status>
                  <span className="grow">
                    {d.run_id ? <a href={`#/runs/${d.run_id}`}>{label(d.pipeline, d.run_id)}</a> : label(d.pipeline, null)}
                    <span className="muted small">
                      {" "}
                      {decisionDetail(d)}
                    </span>
                  </span>
                  <span className="muted small" title={formatTime(d.at)}>
                    {ago(d.at)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}

function ApprovalCard({
  a,
  title,
  focus,
  focusRef,
  comment,
  onComment,
  busy,
  onDecide,
}: {
  a: Approval;
  title: string;
  focus: boolean;
  focusRef: React.RefObject<HTMLInputElement>;
  comment: string;
  onComment: (v: string) => void;
  busy: string | null;
  onDecide: (approve: boolean) => void;
}) {
  const more = promptHasMore(a.prompt);
  const [open, setOpen] = useState(false);
  const mine = busy === a.execution_id;
  const id = `approval-${a.execution_id}`;
  return (
    <section className={`card approval ${focus ? "on" : ""}`} aria-labelledby={`${id}-title`}>
      <div className="approval-head">
        <Icon name="gate" />
        <h3 id={`${id}-title`}>{title}</h3>
        <span className="spacer" />
        <span className="muted small" title={formatTime(a.waiting_since)}>
          waiting {ago(a.waiting_since)}
        </span>
      </div>
      <p className="approval-summary">{promptSummary(a.prompt)}</p>
      {more && (
        <>
          <button type="button" className="link small" aria-expanded={open} aria-controls={`${id}-body`} onClick={() => setOpen((o) => !o)}>
            {open ? "Show less" : "Show everything to approve"}
          </button>
          {open && (
            <div id={`${id}-body`} className="approval-prompt">
              <Markdown text={a.prompt} />
            </div>
          )}
        </>
      )}
      {a.approvers.length > 0 && <p className="small muted">Who can approve: {a.approvers.join(", ")}</p>}
      <div className="row">
        <input
          ref={focus ? focusRef : undefined}
          value={comment}
          placeholder="Reason or note (optional)"
          aria-label={`Reason or note for ${title} (optional)`}
          onChange={(e) => onComment(e.target.value)}
        />
        <button type="button" className="danger" disabled={busy !== null} onClick={() => onDecide(false)}>
          {mine ? "Saving…" : "Reject"}
        </button>
        <button type="button" className="primary" disabled={busy !== null} onClick={() => onDecide(true)}>
          Approve
        </button>
      </div>
      <p className="small muted approval-meta">
        At step {a.node_id} ·{" "}
        <a href={`#/runs/${a.run_id}`}>
          Open the run <span className="mono">{a.run_id}</span>
        </a>
      </p>
    </section>
  );
}
