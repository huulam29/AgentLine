// A run's steps (phase 90): a plain list by default, the graph one click away, and what one step
// made. Technical detail (history, inputs, attempts) is folded under it.
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { runsChanged } from "../lib/live";
import { panels } from "./Chrome";
import { prefs } from "../lib/prefs";
import { formatDuration } from "../lib/feedback";
import { waitingGates } from "../lib/result";
import { runSteps, stepsAs, stepsWord, type RunStep, type StepsAs } from "../lib/runPage";
import { canRetry, colorGroup, formatCost, formatTime, latestByNode, lineageFor, shownStatusOf } from "../lib/runs";
import { nodeKindWord } from "../lib/words";
import type { AiSummary, ArtifactValue, Execution, JournalEntry, LineageItem, RunDetail, TaskInfo } from "../types";
import { loadArtifact } from "../lib/artifacts";
import { Elapsed } from "./Elapsed";
import { Icon, Status, type IconName } from "./Icon";
import { FeedbackBox } from "./RunFeedback";
import { RunGraph } from "./RunGraph";
import { EditedBy, GateDecision, StepOutput } from "./RunResult";
import { TriagePanel, type useTriage } from "./Triage";
import "../styles/steps.css";

const VIEW_KEY = "agentline.run-steps";

export function RunSteps({
  detail,
  ai,
  selected,
  onSelect,
  onChanged,
  triage,
}: {
  detail: RunDetail;
  ai?: AiSummary | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
  onChanged: () => void;
  triage: ReturnType<typeof useTriage>;
}) {
  const [chosen, setChosen] = useState(() => prefs.get(VIEW_KEY));
  const as = stepsAs(detail, chosen, panels.isNarrow());
  const steps = runSteps(detail);
  const choose = (v: StepsAs) => {
    prefs.set(VIEW_KEY, v);
    setChosen(v);
  };
  const open = steps.find((s) => s.id === selected);
  const details = open && <StepDetail key={open.id} detail={detail} step={open} onChanged={onChanged} triage={triage} />;
  return (
    <section className={`run-steps ${as === "graph" ? "as-graph" : ""}`} aria-labelledby="run-steps-title">
      <div className="run-steps-head">
        <h3 id="run-steps-title">Steps</h3>
        <span className="muted small">{stepsWord(steps)}</span>
        <span className="spacer" />
        {detail.pipeline && (
          <div className="tabs" role="group" aria-label="Show the steps as">
            {(["steps", "graph"] as const).map((v) => (
              <button key={v} type="button" className={as === v ? "on" : ""} aria-pressed={as === v} onClick={() => choose(v)}>
                {v === "steps" ? "Steps" : "Graph"}
              </button>
            ))}
          </div>
        )}
      </div>
      {!detail.pipeline && (
        <p className="muted small">The pipeline of this run was renamed or deleted. These are the steps it ran.</p>
      )}
      {as === "graph" ? (
        <>
          <RunGraph detail={detail} ai={ai} selected={selected} onSelect={onSelect} />
          {open ? (
            <div className="step on run-step-alone">
              <StepHead step={open} />
              {details}
            </div>
          ) : (
            <p className="help">Choose a step to see what it made.</p>
          )}
        </>
      ) : (
        <ol className="step-list">
          {steps.map((s) => (
            <li key={s.id} id={`run-step-${s.id}`} className={`step ${s.id === selected ? "on" : ""}`}>
              <button
                type="button"
                className="step-main"
                aria-expanded={s.id === selected}
                aria-controls={s.id === selected ? "run-step-detail" : undefined}
                onClick={() => onSelect(s.id === selected ? null : s.id)}
              >
                <StepHead step={s} />
                <Icon name="chevronDown" className={`step-open ${s.id === selected ? "up" : ""}`} />
              </button>
              {s.id === selected && details}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function StepHead({ step: s }: { step: RunStep }) {
  const kind = s.type === "?" ? "" : s.type === "agent" ? "AI step" : nodeKindWord(s.type);
  const facts = [
    kind,
    s.keptFrom && "kept from the earlier run",
    !s.keptFrom && s.took !== null && (s.type === "gate" ? `decided after ${formatDuration(s.took)}` : formatDuration(s.took)),
    s.cost > 0 && formatCost(s.cost),
    s.rounds > 1 && `ran ${s.rounds} times`,
    s.tasks && `${s.tasks.done} of ${s.tasks.total} parts done${s.tasks.failed ? `, ${s.tasks.failed} failed` : ""}`,
  ].filter(Boolean);
  return (
    <>
      <span className="step-n" aria-hidden="true">
        {s.n}
      </span>
      <span className="step-text">
        <span className="step-title-row">
          <span className="step-title">{s.title}</span>
          <Status s={s.status} nodeType={s.type}>
            {s.word}
          </Status>
        </span>
        {s.line && <span className="step-line">{s.line}</span>}
        <span className="step-meta">
          {s.type !== "?" && <Icon name={s.type as IconName} />}
          {facts.join(" · ")}
          {s.since !== null && (
            <span>
              {facts.length > 0 && "· "}
              {s.status === "waiting" ? "waiting for " : "working for "}
              <Elapsed since={s.since} />
            </span>
          )}
        </span>
      </span>
    </>
  );
}

/** One step: what it made first, then feedback and what can be done; the rest is folded. */
function StepDetail({
  detail,
  step,
  onChanged,
  triage,
}: {
  detail: RunDetail;
  step: RunStep;
  onChanged: () => void;
  triage: ReturnType<typeof useTriage>;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [technical, setTechnical] = useState(false);
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: "nearest" }); // a Promise in new Chromium: not a cleanup
  }, []);
  useEffect(() => setMsg(null), [step.status]);
  const state = latestByNode(detail.executions).get(step.id);
  if (!state)
    return (
      <div className="step-detail" id="run-step-detail" ref={box}>
        <p className="muted">{detail.run.terminal ? "The run ended before this step." : "This step hasn't started yet."}</p>
      </div>
    );
  const x = state.latest;
  const execs = [...state.all].sort((a, b) => b.iteration - a.iteration);
  const tasks = (detail.tasks ?? []).filter((t) => t.execution_id === x.id);
  const failed = detail.node_counts?.[step.id]?.failed ?? 0;
  const gate = waitingGates(detail).find((g) => g.node === step.id);
  const retry = async () => {
    setBusy(true);
    try {
      const r = await api.retryRun(detail.run.id, step.id);
      setMsg(r.retried ? "Trying again…" : "Nothing to try again.");
      runsChanged();
      onChanged();
    } catch (e) {
      setMsg(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="step-detail" id="run-step-detail" ref={box}>
      {gate && <GateDecision runId={detail.run.id} runLabel={detail.run.flow} gate={gate} onDone={onChanged} />}
      {x.error && x.status !== "done" && <p className="step-error">{x.error}</p>}
      {canRetry(x.status) && (
        <div className="row">
          <button
            type="button"
            disabled={busy}
            title={tasks.length ? "Runs only the parts that failed; finished ones are kept" : "Runs this step again"}
            onClick={() => void retry()}
          >
            {tasks.length && failed ? `Try the ${failed} failed part${failed === 1 ? "" : "s"} again` : "Try this step again"}
          </button>
        </div>
      )}
      {msg && (
        <p className="small muted" role="status">
          {msg}
        </p>
      )}
      {step.keptFrom && (
        <p className="small muted">
          This step didn't run again: it kept its result from <a href={`#/runs/${step.keptFrom}`}>the run you asked to change</a>.
        </p>
      )}
      <StepOutput detail={detail} execution={x} />
      {x.status === "done" && step.type !== "gate" && <FeedbackBox runId={detail.run.id} node={step.id} iteration={x.iteration} />}
      <TriagePanel run={detail.run.id} node={step.id} {...triage} status={x.status} onRunChanged={onChanged} />
      {tasks.length > 0 && <TaskTable tasks={tasks} />}
      <details className="run-fold" onToggle={(e) => setTechnical(e.currentTarget.open)}>
        <summary>Technical details: what went in, history and every try</summary>
        {technical && (
          <>
            <p className="small muted">
              Step id <code>{step.id}</code>
            </p>
            <Journal runId={detail.run.id} nodeId={step.id} version={detail.run.updated_at} />
            {execs.map((e) => (
              <ExecCard key={e.id} x={e} detail={detail} />
            ))}
          </>
        )}
      </details>
    </div>
  );
}

function nodeTypeOf(detail: RunDetail, nodeId: string): string | undefined {
  return detail.pipeline?.model.nodes.find((n) => n.id === nodeId)?.type ?? undefined;
}

function preview(v: unknown): string {
  const t = typeof v === "string" ? v : JSON.stringify(v);
  return t && t.length > 60 ? `${t.slice(0, 57)}…` : (t ?? "");
}

function TaskTable({ tasks }: { tasks: TaskInfo[] }) {
  return (
    <section className="exec">
      <h4>Parts</h4>
      <table className="table tasks">
        <thead>
          <tr>
            <th>#</th>
            <th>Status</th>
            <th>Tries</th>
            <th>Works on</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((t) => (
            <tr key={t.idx} className={`run-${colorGroup(t.status)}`}>
              <td>{t.idx}</td>
              <td>
                <Status s={t.status} />
              </td>
              <td>{t.attempts}</td>
              <td className="mono small" title={t.error ?? undefined}>
                {preview(t.item)}
                {t.error && <div className="issue small">{t.error}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Journal({ runId, nodeId, version }: { runId: string; nodeId: string; version: number }) {
  const [entries, setEntries] = useState<JournalEntry[] | null>(null);
  const [open, setOpen] = useState(true);
  useEffect(() => {
    let live = true;
    api
      .journal(runId, nodeId)
      .then((r) => live && setEntries(r.journal))
      .catch(() => live && setEntries([]));
    return () => {
      live = false;
    };
  }, [runId, nodeId, version]);
  return (
    <section className="exec">
      <h4>
        <button type="button" className="link" onClick={() => setOpen((v) => !v)}>
          {open ? "▾" : "▸"} History {entries ? `(${entries.length})` : ""}
        </button>
      </h4>
      {open && entries && (
        <ol className="journal">
          {[...entries].reverse().map((e) => (
            <li key={e.id} className={`j-${e.kind}`}>
              <span className="muted small">{formatTime(e.at)}</span>{" "}
              {e.iteration > 1 && <span className="badge">#{e.iteration}</span>}{" "}
              {e.task != null && <span className="badge">task {e.task}</span>} {e.message}
              {typeof e.detail.error === "string" && <div className="issue small">{e.detail.error}</div>}
            </li>
          ))}
          {entries.length === 0 && <li className="muted">No history yet.</li>}
        </ol>
      )}
    </section>
  );
}

function ExecCard({ x, detail }: { x: Execution; detail: RunDetail }) {
  const lin = lineageFor(detail, x.id);
  const attachments = (x.detail.attachments ?? {}) as Record<
    string,
    { ref: string; size: number; summary?: string }
  >;
  const rest = Object.fromEntries(Object.entries(x.detail).filter(([k]) => k !== "attachments"));
  return (
    <section className="exec">
      <h4>
        <span className="mono">{x.key}</span>{" "}
        <Status s={shownStatusOf(x)} nodeType={nodeTypeOf(detail, x.node_id)} pill />
      </h4>
      <dl className="kv">
        <dt>Try</dt>
        <dd>
          {x.attempt}
          {x.reclaims ? ` (${x.reclaims} reclaims)` : ""}
        </dd>
        <dt>Cost</dt>
        <dd>{formatCost(x.cost_usd)}</dd>
        <dt>Started</dt>
        <dd>{formatTime(x.started_at)}</dd>
        <dt>Finished</dt>
        <dd>{formatTime(x.finished_at)}</dd>
        {x.reason && (
          <>
            <dt>Reason</dt>
            <dd>{x.reason}</dd>
          </>
        )}
      </dl>
      {x.error && <pre className="error">{x.error}</pre>}
      {lin && lin.reads.length > 0 && (
        <>
          <h5>Inputs</h5>
          {lin.reads.map((r) => (
            <ArtifactRow key={`r-${r.name}-${r.hash}`} item={r} />
          ))}
        </>
      )}
      {lin && lin.writes.length > 0 && (
        <>
          <h5>Outputs</h5>
          {lin.writes
            .filter((w) => !(w.name in attachments))
            .map((w) => (
              <ArtifactRow key={`w-${w.name}-${w.hash}`} item={w} />
            ))}
          <EditedBy detail={detail} node={x.node_id} />
        </>
      )}
      {Object.keys(attachments).length > 0 && (
        <>
          <h5>Transcript and attachments</h5>
          {Object.entries(attachments).map(([name, a]) => (
            <ArtifactRow
              key={name}
              item={{ name, hash: a.ref, summary: a.summary ?? "", size: a.size }}
            />
          ))}
        </>
      )}
      {Object.keys(rest).length > 0 && (
        <details>
          <summary>More</summary>
          <pre className="mono small">{JSON.stringify(rest, null, 2)}</pre>
        </details>
      )}
    </section>
  );
}

function ArtifactRow({ item }: { item: LineageItem }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState<ArtifactValue | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const toggle = () => {
    setOpen(!open);
    if (!value && !open)
      loadArtifact(item.hash)
        .then(setValue)
        .catch((e: Error) => setErr(e.message));
  };
  return (
    <div className="artifact">
      <button className="link artifact-head" onClick={toggle} aria-expanded={open}>
        {open ? "▾" : "▸"} <code>{item.name}</code>
        {item.from && <span className="muted small"> from {item.from}</span>}
        {item.size != null && <span className="muted small"> · {item.size} B</span>}
      </button>
      <div className="summary small">{item.summary}</div>
      {open && (
        <div className="artifact-body">
          {err && <p className="error">{err}</p>}
          {!value && !err && <p className="muted">Loading…</p>}
          {value && (
            <>
              <pre className="mono small">
                {value.encoding === "json"
                  ? JSON.stringify(value.value, null, 2)
                  : value.encoding === "text"
                    ? String(value.value)
                    : `(binary, ${value.media_type}, base64)\n${String(value.value).slice(0, 2000)}`}
              </pre>
              {value.truncated && <p className="muted small">Truncated at 1 MiB.</p>}
            </>
          )}
        </div>
      )}
    </div>
  );
}
