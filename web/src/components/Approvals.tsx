// Gates waiting for a person (GET /api/approvals): approve or reject with a reason, and the
// recent decisions (GET /api/approvals/history): who approved or rejected what, and why.
// `#/approvals?reject=<execution>` (Reject… on a notification) focuses that gate's reason box.
import { useEffect, useRef, useState } from "react";
import { ApiError, api, type Approval, type ApprovalDecision } from "../api";
import { grouped } from "../lib/lists";
import { pipelineTitle } from "../lib/titles";
import type { ListRef } from "../types";
import { ago, decisionDetail, promptHasMore, promptSummary, waitingFor } from "../lib/approvals";
import { decisionToast, onRunsChanged, runsChanged, statusAfter, toast } from "../lib/live";
import { againSentence } from "../lib/result";
import { runLabel, runTitle } from "../lib/runList";
import { formatTime } from "../lib/runs";
import { askForChanges } from "./AskChanges";
import { Icon, Status } from "./Icon";
import { Markdown } from "./Markdown";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

export function Approvals({ onChanged }: { onChanged?: () => void }) {
  const [items, setItems] = useState<Approval[] | null>(null);
  const [history, setHistory] = useState<ApprovalDecision[]>([]);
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
    Promise.all([api.approvals(), api.approvalHistory(10).catch(() => [] as ApprovalDecision[])])
      .then(([a, h]) => {
        setItems(a);
        setHistory(h);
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
  const label = (x: Approval | ApprovalDecision) => runTitle({ flow: x.pipeline, title: x.title, number: x.number });
  const decide = async (a: Approval, approve: boolean) => {
    setBusy(a.execution_id);
    setError(null);
    try {
      await (approve ? api.approve : api.reject)(a.run_id, a.node_id, (comments[a.execution_id] ?? "").trim());
      setGone((g) => new Set(g).add(a.execution_id));
      const after = approve ? await statusAfter(() => api.run(a.run_id)) : null;
      toast(decisionToast(approve, label(a), undefined, after), approve ? "done" : "neutral");
      onChanged?.();
      runsChanged();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(null);
    }
  };
  const [refused, setRefused] = useState<{ id: string; why: string } | null>(null);
  const change = async (a: Approval) => {
    const words = (comments[a.execution_id] ?? "").trim();
    if (!words) {
      setRefused({ id: a.execution_id, why: "Write what should change first." });
      document.getElementById(`approval-${a.execution_id}-note`)?.focus();
      return;
    }
    setBusy(a.execution_id);
    const why = await askForChanges(a.run_id, words, a.node_id);
    setBusy(null);
    setRefused(why ? { id: a.execution_id, why } : null);
    if (!why) onChanged?.();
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
          grouped(waiting).map((g) => g.kind === "list" && !g.all.some((a) => a.execution_id === rejecting) ? (
            <ListCard key={g.list.id} list={g.list} all={g.all} />
          ) : (g.kind === "list" ? g.all : [g.a]).map((a) => (
            <ApprovalCard
              key={a.execution_id}
              a={a}
              title={label(a)}
              sub={a.title ? runLabel({ flow: a.pipeline, number: a.number }) : ""}
              focus={a.execution_id === rejecting}
              focusRef={focusRef}
              comment={comments[a.execution_id] ?? ""}
              onComment={(v) => {
                setComments({ ...comments, [a.execution_id]: v });
                setRefused(null);
              }}
              problem={refused?.id === a.execution_id ? refused.why : null}
              busy={busy}
              onDecide={(approve) => void decide(a, approve)}
              onChange={() => void change(a)}
            />
          )))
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
                    {d.run_id ? <a href={`#/runs/${d.run_id}`}>{label(d)}</a> : label(d)}
                    <span className="muted small">
                      {" "}
                      {d.title ? `${runLabel({ flow: d.pipeline, number: d.number })} · ` : ""}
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

/** The answers of one list: gone through one after the other, never approved all at once. */
function ListCard({ list, all }: { list: ListRef; all: Approval[] }) {
  return (
    <section className="card approval" aria-label={`The list ${list.title}`}>
      <div className="approval-head">
        <Icon name="gate" />
        <h3>
          <a href={`#/lists/${list.id}`}>{list.title}</a>
        </h3>
        <span className="muted small">a list of {pipelineTitle(all[0].pipeline)}</span>
      </div>
      <p className="approval-summary">
        {all.length === 1 ? "One answer waits for your OK." : `${all.length} answers wait for your OK. Each one leads to the next.`}
      </p>
      <div className="row">
        <a className="button-link primary" href={`#/runs/${all[0].run_id}`}>
          {all.length === 1 ? "Read and decide" : "Go through them"}
        </a>
      </div>
    </section>
  );
}

function ApprovalCard({
  a,
  title,
  sub,
  focus,
  focusRef,
  comment,
  onComment,
  busy,
  onDecide,
  onChange,
  problem,
}: {
  a: Approval;
  title: string;
  /** the pipeline and number, when the title doesn't say them */
  sub: string;
  focus: boolean;
  focusRef: React.RefObject<HTMLInputElement>;
  comment: string;
  onComment: (v: string) => void;
  busy: string | null;
  onDecide: (approve: boolean) => void;
  onChange: () => void;
  problem: string | null;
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
        {sub && <span className="muted small">{sub}</span>}
        <span className="spacer" />
        <span className="muted small" title={formatTime(a.waiting_since)}>
          {waitingFor(a.waiting_since)}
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
          id={`${id}-note`}
          value={comment}
          placeholder={a.changes ? "What should change, or a note" : "Reason or note (optional)"}
          aria-label={a.changes ? `What should change, or a note, for ${title}` : `Reason or note for ${title} (optional)`}
          onChange={(e) => onComment(e.target.value)}
        />
        <button type="button" className="danger" disabled={busy !== null} onClick={() => onDecide(false)}>
          {mine ? "Saving…" : "Reject"}
        </button>
        {a.changes && (
          <button type="button" disabled={busy !== null} onClick={onChange} title="The AI changes this result in a new run, and asks you again">
            Ask for changes
          </button>
        )}
        <button type="button" className="primary" disabled={busy !== null} onClick={() => onDecide(true)}>
          Approve
        </button>
      </div>
      {problem && (
        <p className="small issue" role="alert">
          {problem}
        </p>
      )}
      {a.changes && againSentence(a.changes) && <p className="small muted">If you ask for changes: {againSentence(a.changes)}</p>}
      <p className="small muted approval-meta">
        At step {a.node_id} ·{" "}
        <a href={`#/runs/${a.run_id}`}>Open the run</a>
      </p>
    </section>
  );
}
