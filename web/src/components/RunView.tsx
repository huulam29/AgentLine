// One run (phase 90): the first thing on the page is what a person needs now (the result, what to
// approve, what went wrong, or where it is), then the steps, then everything else, folded.
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { gateInputs, runRejection, shownStatus, waitingGates, wasCut, type WaitingGate } from "../lib/result";
import { openCompare } from "../lib/compare";
import { onRunsChanged, runStamp, runsChanged, toast } from "../lib/live";
import { latestReview } from "../lib/review";
import { archiveProblem, archivedWords, deletedWords, deleteQuestion, runLabel, runTitle } from "../lib/runList";
import { isSecondTry, progress, runLead, runProblem, runSteps } from "../lib/runPage";
import { formatCost, formatTime, pollDelay } from "../lib/runs";
import { lightWhilePrinting } from "../lib/print";
import { latestTriage } from "../lib/triage";
import { stepLine } from "../lib/usual";
import type { AiSummary, RunDetail } from "../types";
import { CompareDialog } from "./CompareDialog";
import { CopyPath } from "./CopyPath";
import { Elapsed } from "./Elapsed";
import { Icon, Status } from "./Icon";
import { ReviewChip, ReviewPanel, useReviews } from "./Review";
import { RunChat } from "./RunChat";
import { FeedbackBox, MetricsPanel } from "./RunFeedback";
import { RunMenu } from "./RunList";
import { RunNext, runAgain } from "./RunNext";
import { RenameForm } from "./RunRename";
import { ListStrip } from "./ListsPage";
import { GateDecision, RunResult, useGateOutput } from "./RunResult";
import { RunSteps } from "./RunSteps";
import { TriageChip, TriagePanel, useTriage } from "./Triage";
import "../styles/run-page.css";

const TRIAGED = new Set(["dead", "needs-review"]);

const showSoon = (id: string) =>
  requestAnimationFrame(() => {
    document.getElementById(id)?.scrollIntoView({ block: "start" });
  });

export function RunView({ id, ai }: { id: string; ai?: AiSummary | null }) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [node, setNode] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0); // bumped after a retry: poll again now
  const again = () => setRefresh((n) => n + 1);
  const stamp = useRef(""); // the run's status@updated_at last seen: a change tells the list
  const telling = useRef(false);
  useEffect(
    () =>
      onRunsChanged(() => {
        if (!telling.current) setRefresh((n) => n + 1);
      }),
    [],
  );
  useEffect(() => lightWhilePrinting(), []);
  const [renaming, setRenaming] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const triage = useTriage(id, detail?.run.status, detail?.run.updated_at);
  const reviews = useReviews(id, detail?.run.status, detail?.run.updated_at);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const d = await api.run(id);
        if (!live) return;
        setDetail(d);
        setError(null);
        const now = runStamp(d.run);
        if (stamp.current && stamp.current !== now) {
          telling.current = true; // our own news: don't reload for it
          runsChanged();
          telling.current = false;
        }
        stamp.current = now;
        timer = setTimeout(tick, pollDelay(d.run.status)); // slowly once ended: it can change elsewhere
      } catch (e) {
        if (live) setError(e instanceof ApiError && e.status === 404 ? "This run isn't here. It may have been deleted." : (e as Error).message);
        timer = setTimeout(tick, 2000);
      }
    };
    void tick();
    return () => {
      live = false;
      if (timer) clearTimeout(timer);
    };
  }, [id, refresh]);

  if (error && !detail) return <div className="error pad">{error}</div>;
  if (!detail) return <div className="muted pad">Loading…</div>;
  const r = detail.run;
  const name = runTitle(r);
  const tidy = async (body: { pinned?: boolean; archived?: boolean }) => {
    try {
      await api.editRun(r.id, body);
      toast(body.archived !== undefined ? archivedWords(1, [], body.archived) : body.pinned ? "Pinned to the top." : "Unpinned.", "neutral");
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const remove = async () => {
    if (!window.confirm(deleteQuestion(1, name))) return;
    try {
      const got = await api.deleteRuns([r.id]);
      toast(deletedWords(got.deleted.length, got.skipped), got.deleted.length ? "neutral" : "error");
      if (got.deleted.length) location.hash = "#/runs";
      runsChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const gates = waitingGates(detail);
  const rejection = runRejection(detail);
  const status = shownStatus(detail);
  const lead = runLead(detail);
  const gatekeeper = detail.pipeline?.model.nodes.find((n) => n.type === "chat")?.id;
  const chat = gatekeeper && <RunChat runId={r.id} agentName={gatekeeper} onRunChanged={again} />;
  const lastTriage = latestTriage(triage.records);
  const lastReview = latestReview(reviews.records);
  return (
    <div className="run">
      <div className="toolbar">
        {renaming ? (
          <RenameForm id={r.id} title={name} onDone={() => setRenaming(false)} />
        ) : (
          <>
            <span className="run-heading">
              <h2 className="run-name">{name}</h2>
              <span className="small muted">
                {[r.title && runLabel(r), formatTime(r.created_at), r.archived && "Archived"].filter(Boolean).join(" · ")}
              </span>
            </span>
            <RunMenu
              r={{ pinned: r.pinned === true, archived: r.archived === true }}
              title={name}
              problem={archiveProblem(r)}
              onRename={() => setRenaming(true)}
              onAgain={() => void runAgain(r.id)}
              onCompare={() => setComparing(true)}
              onPin={() => void tidy({ pinned: !r.pinned })}
              onArchive={() => void tidy({ archived: !r.archived })}
              onDelete={() => void remove()}
            />
          </>
        )}
        <Status s={status} pill>
          {gates.length ? "Waiting for approval" : undefined}
        </Status>
        {lastTriage && <TriageChip record={lastTriage} onClick={() => showSoon("run-triage")} />}
        {lastReview && (
          <ReviewChip
            record={lastReview}
            onClick={() => {
              setReviewOpen(true);
              showSoon("run-review");
            }}
          />
        )}
        <span className="spacer" />
        {!r.terminal && <span className="muted small">Updates by itself</span>}
      </div>
      <div className="run-page">
        <div className="run-main">
          {r.list && <ListStrip key={r.list.id} list={r.list} run={r.id} />}
          {gates.map((g) => (
            <GateCard key={g.execution.id} detail={detail} gate={g} name={name} onDone={again} />
          ))}
          {(lead === "result" || lead === "rejected" || lead === "cancelled") && (
            <>
              <RunResult detail={detail} name={name} />
              <div className="run-after">
                <RunNext detail={detail} />
                {isSecondTry(detail) && <CompareWithEarlier id={r.id} />}
                <FeedbackBox runId={r.id} />
              </div>
            </>
          )}
          {lead === "problem" && <ProblemCard detail={detail} onChanged={again} />}
          {(lead === "going" || lead === "limit") && !gates.length && <ProgressCard detail={detail} limit={lead === "limit"} />}
          {((TRIAGED.has(status) && !rejection && !detail.failure?.provider) || triage.records.length > 0) && (
            <div id="run-triage">
              <TriagePanel run={r.id} {...triage} status={r.status} onRunChanged={again} />
            </div>
          )}
          {chat}
        </div>
        <RunSteps detail={detail} ai={ai} selected={node} onSelect={setNode} onChanged={again} triage={triage} />
        <div className="run-main run-rest">
          <details className="run-fold">
            <summary>Details: time, cost and report</summary>
            <p className="small muted">
              Cost {formatCost(r.cost_usd)}
              {r.budget_usd != null ? ` of at most ${formatCost(r.budget_usd)}` : ""} · Run id <CopyPath path={r.id} />
            </p>
            <MetricsPanel runId={r.id} version={r.updated_at} />
            {lead === "problem" && <FeedbackBox runId={r.id} />}
          </details>
          {(r.terminal || reviews.records.length > 0) && (
            <details className="run-fold" id="run-review" open={reviewOpen} onToggle={(e) => setReviewOpen(e.currentTarget.open)}>
              <summary>Review: what could go better next time</summary>
              <ReviewPanel run={r.id} status={r.status} {...reviews} />
            </details>
          )}
        </div>
      </div>
      {comparing && <CompareDialog run={r} onClose={() => setComparing(false)} />}
    </div>
  );
}

/** A waiting approval with the full output it asks about. */
function GateCard({ detail, gate, name, onDone }: { detail: RunDetail; gate: WaitingGate; name: string; onDone: () => void }) {
  const output = useGateOutput(detail, gate);
  return <GateDecision runId={detail.run.id} runLabel={name} gate={gate} output={output} onDone={onDone} changes={detail.changes} editable={detail.editable?.[gate.node]} cut={wasCut(gateInputs(detail, gate.node))} lead />;
}

/** Where a run that is going is, in one line. */
function ProgressCard({ detail, limit }: { detail: RunDetail; limit: boolean }) {
  const p = progress(runSteps(detail), detail.retry_reason);
  return (
    <section className="run-card run-progress" aria-label="Progress">
      <h3 role="status">
        <Icon name={limit || p.waiting ? "wait" : "spinner"} className={limit || p.waiting ? "" : "spin"} />
        <span>{limit ? "Waiting for a usage limit" : p.title}</span>
      </h3>
      {limit ? (
        <p>{detail.run.error ?? "The AI provider's limit is used up. The run goes on by itself."}</p>
      ) : (
        <>
          {p.line && <p>{p.line}</p>}
          {p.since !== null && (
            <p className="muted small">
              {p.waiting ? "Waiting for " : "Working for "}
              <Elapsed since={p.since} />
              {stepLine(detail.usual, p.step) && <>. {stepLine(detail.usual, p.step)}</>}
            </p>
          )}
        </>
      )}
    </section>
  );
}

/** What went wrong, and what to do about it. */
function ProblemCard({ detail, onChanged }: { detail: RunDetail; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const p = runProblem(detail);
  if (!p) return null;
  const failed = detail.run.status === "dead";
  const retry = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.retryRun(detail.run.id, p.step ?? undefined);
      if (!r.retried) setError("There is nothing to try again.");
      runsChanged();
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className={`run-card ${failed ? "run-failed" : "run-stuck"}`} aria-label="What went wrong">
      <h3>
        <Icon name="alert" /> {p.title}
      </h3>
      <p>{p.sentence}</p>
      <p className="muted">{p.todo}</p>
      <div className="row">
        {p.link && (
          <a className="button-link primary" href={p.link.href} {...(p.link.href.startsWith("#") ? {} : { target: "_blank", rel: "noopener noreferrer" })}>
            {p.link.label}
          </a>
        )}
        {!p.noChat && (
          <a className={`button-link ${p.link ? "" : "primary"}`} href={`#/fix/run/${detail.run.id}`} title="Ask the Chat to find the cause and propose a fix">
            Fix with Chat
          </a>
        )}
        <button type="button" disabled={busy} onClick={() => void retry()}>
          {busy ? "Trying again…" : "Try this step again"}
        </button>
      </div>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
      {p.technical && p.technical !== p.sentence && (
        <details>
          <summary className="small muted">Technical details</summary>
          <pre className="mono small">{p.technical}</pre>
        </details>
      )}
    </section>
  );
}

/** On a second try: is it any better than the one it was tried again from? */
function CompareWithEarlier({ id }: { id: string }) {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          const { suggested } = await api.compareWith(id);
          if (suggested) openCompare(suggested.id, id);
          else toast("The earlier run isn't there any more.", "neutral");
        } catch (e) {
          toast((e as Error).message, "error");
        } finally {
          setBusy(false);
        }
      }}
    >
      Compare with the earlier try
    </button>
  );
}
