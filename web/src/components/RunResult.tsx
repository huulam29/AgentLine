// What a run came to, for people (phase 56): the Result of a finished run (readable, with
// Copy and Save), the step a failed run stopped at, and Approve / Reject for a waiting gate.
import { useEffect, useId, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { loadArtifact } from "../lib/artifacts";
import { changedParts, hasBadNumber } from "../lib/edits";
import { copyText } from "../lib/clipboard";
import { plainText } from "../lib/exports";
import { pipelineTitle } from "../lib/approvals";
import { canPrint } from "../lib/print";
import {
  againSentence,
  canTryAgain,
  gateInputs,
  inDeclaredOrder,
  outputShape,
  partTitles,
  rejectionSentence,
  resultSources,
  runRejection,
  valueToText,
  wasCut,
  type Rejection,
  type ResultSource,
  type WaitingGate,
} from "../lib/result";
import { decisionToast, runsChanged, statusAfter, toast } from "../lib/live";
import { asTable, isFigure, type DataTable } from "../lib/table";
import { fieldLabel } from "../lib/words";
import { formatTime, latestByNode, lineageFor } from "../lib/runs";
import type { ArtifactValue, Changes, Execution, RunDetail } from "../types";
import { TeachStep } from "./TeachStep";
import { AskChanges, askForChanges } from "./AskChanges";
import { EditOutput } from "./EditOutput";
import { Deliveries } from "./Deliveries";
import { Icon, Status } from "./Icon";
import { Markdown, TableBox } from "./Markdown";
import { SaveMenu } from "./SaveMenu";
import { TryAgain } from "./TryAgain";

/** A list of flat objects as a table. An empty cell shows a dash, a short list its own bullets. */
function ValueTable({ table, label }: { table: DataTable; label: string }) {
  const cell = (v: unknown) =>
    v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length) ? (
      <span className="muted" title="Not given">
        –
      </span>
    ) : (
      <ValueView value={v} depth={1} />
    );
  return (
    <TableBox label={label} stack>
      <thead>
        <tr>
          {table.keys.map((k) => (
            <th key={k} scope="col">
              {fieldLabel(k)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {table.rows.map((r, i) => (
          <tr key={i}>
            {r.map((v, n) => (
              <td key={n} data-label={fieldLabel(table.keys[n])} className={isFigure(v) ? "figure" : undefined}>
                {cell(v)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </TableBox>
  );
}

/** Copies one text of a result on its own (the reply, the email), without the rest. */
function CopyText({ label, text }: { label: string; text: string }) {
  const [said, setSaid] = useState("");
  return (
    <button
      type="button"
      className="link copy-field"
      aria-label={`Copy ${label}`}
      onClick={async () => {
        setSaid((await copyText(plainText(text))) ? "Copied" : "Couldn't copy");
        setTimeout(() => setSaid(""), 2000);
      }}
    >
      <Icon name="copy" /> <span role="status">{said || "Copy"}</span>
    </button>
  );
}

/** A value laid out for reading: text as Markdown, fields with labels, lists as bullets, lists of
 * flat objects as tables. With `copyable`, longer texts get their own Copy button. */
export function ValueView({
  value,
  depth = 0,
  label = "Table",
  copyable = false,
}: {
  value: unknown;
  depth?: number;
  label?: string;
  copyable?: boolean;
}) {
  if (value === null || value === undefined || value === "") return <span className="muted">(empty)</span>;
  if (typeof value === "string") return <Markdown text={value} />;
  if (typeof value === "boolean") return <span>{value ? "Yes" : "No"}</span>;
  if (typeof value !== "object") return <span>{String(value)}</span>;
  if (depth > 5) return <pre className="mono small">{JSON.stringify(value, null, 2)}</pre>;
  if (Array.isArray(value)) {
    if (!value.length) return <span className="muted">(none)</span>;
    const table = asTable(value);
    if (table) return <ValueTable table={table} label={label} />;
    return (
      <ul className="result-list">
        {value.map((v, i) => (
          <li key={i}>
            <ValueView value={v} depth={depth + 1} />
          </li>
        ))}
      </ul>
    );
  }
  const entries = Object.entries(value as Record<string, unknown>);
  if (!entries.length) return <span className="muted">(empty)</span>;
  return (
    <dl className="result-fields">
      {entries.map(([k, v]) => (
        <div key={k} className="result-field">
          <dt>
            {fieldLabel(k)}
            {copyable && typeof v === "string" && v.length > 80 && <CopyText label={fieldLabel(k)} text={v} />}
          </dt>
          <dd>
            <ValueView value={v} depth={depth + 1} label={fieldLabel(k)} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

interface Loaded {
  node: string;
  hash: string;
  name: string;
  title: string;
  value: unknown;
  truncated: boolean;
}

function readable(a: ArtifactValue): unknown {
  if (a.encoding === "base64") return `(a file: ${a.media_type}, ${a.size} bytes)`;
  return a.value;
}

/** The outputs of some steps, titled and in the order the steps declared their fields. */
export function loadParts(detail: RunDetail, sources: ResultSource[]): Promise<Loaded[]> {
  const items = sources.flatMap((s) => s.items.map((it) => ({ node: s.node, name: it.name, hash: it.hash })));
  const titles = partTitles(items);
  return Promise.all(
    items.map(async (it, i) => {
      const a = await loadArtifact(it.hash);
      return { node: it.node, hash: it.hash, name: it.name, title: titles[i], value: inDeclaredOrder(readable(a), outputShape(detail, it.node)), truncated: a.truncated };
    }),
  );
}

/** What one step made, laid out for reading. Nothing for a step without an output. */
export function StepOutput({ detail, execution }: { detail: RunDetail; execution: Execution }) {
  const attached = (execution.detail.attachments ?? {}) as Record<string, unknown>;
  const items = (lineageFor(detail, execution.id)?.writes ?? []).filter((w) => !(w.name in attached));
  const isGate = execution.detail.kind === "gate";
  const parts = useParts(detail, isGate ? [] : [{ node: execution.node_id, execution, items }]);
  if (!parts?.length) return null;
  return (
    <section className="step-output" aria-label="What this step made">
      <h4>What this step made</h4>
      <GateOutputView parts={parts} />
    </section>
  );
}

/** The parts of some steps' outputs, read again only when they change; null while reading (or
 * when they can't be read). */
function useParts(detail: RunDetail, sources: ResultSource[]): Loaded[] | null {
  const hashes = sources.flatMap((s) => s.items.map((i) => i.hash)).join(",");
  const [loaded, setLoaded] = useState<Loaded[] | null>(null);
  useEffect(() => {
    if (!hashes) {
      setLoaded(null);
      return;
    }
    let live = true;
    loadParts(detail, sources)
      .then((xs) => live && setLoaded(xs))
      .catch(() => live && setLoaded(null));
    return () => {
      live = false;
    };
  }, [hashes]); // the sources follow from the hashes
  return loaded;
}

/** A rejected run: who said no and why, trying again with that feedback, and what was rejected. */
function Rejected({ detail, name, rejection }: { detail: RunDetail; name: string; rejection: Rejection }) {
  const parts = useParts(detail, rejection.node ? gateInputs(detail, rejection.node) : []);
  return (
    <section className="run-card result result-rejected" aria-label="Result">
      <h3>
        <Icon name="ban" /> Rejected
      </h3>
      <p>{rejectionSentence(rejection)}</p>
      {canTryAgain(detail.run.status) && <TryAgain key={detail.run.id} runId={detail.run.id} reason={rejection.comment} runLabel={name} />}
      {parts && parts.length > 0 && (
        <>
          <h4>What was rejected</h4>
          <GateOutputView parts={parts} />
        </>
      )}
    </section>
  );
}

/** Says that a person corrected this step's output before approving, with the AI's version on request. */
export function EditedBy({ detail, node }: { detail: RunDetail; node: string }) {
  const execution = latestByNode(detail.executions).get(node)?.latest;
  const e = execution && lineageFor(detail, execution.id)?.writes.find((w) => w.edited)?.edited;
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState<unknown>(null);
  const from = e?.from;
  useEffect(() => {
    if (!open || !from) return;
    let live = true;
    loadArtifact(from)
      .then((a) => live && setValue(inDeclaredOrder(readable(a), outputShape(detail, node))))
      .catch((x) => live && setValue(`Couldn't load it: ${(x as Error).message}`));
    return () => {
      live = false;
    };
  }, [open, from]);
  if (!e) return null;
  return (
    <div className="edited-by small muted">
      Edited by {e.by} before it was approved, {formatTime(e.at)}.
      <details onToggle={(x) => setOpen(x.currentTarget.open)}>
        <summary>What the AI had written</summary>
        {value === null ? "Loading…" : <ValueView value={value} />}
      </details>
      <TeachStep runId={detail.run.id} pipeline={detail.run.flow} node={node} />
    </div>
  );
}

/** The Result of a run that ended: what it made, that it was rejected, or that it was cancelled. */
export function RunResult({ detail, name }: { detail: RunDetail; name: string }) {
  const r = detail.run;
  const sources = r.status === "done" ? resultSources(detail) : [];
  const hashes = sources.flatMap((s) => s.items.map((i) => i.hash)).join(",");
  const [loaded, setLoaded] = useState<Loaded[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    if (!hashes) return;
    let live = true;
    loadParts(detail, sources)
      .then((xs) => live && setLoaded(xs))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [hashes]); // the sources follow from the hashes

  const rejection = runRejection(detail);
  if (rejection) return <Rejected detail={detail} name={name} rejection={rejection} />;
  if (r.status === "cancelled") {
    return (
      <section className="run-card result" aria-label="Result">
        <h3>Cancelled</h3>
        <p className="muted">This run was cancelled before it finished.</p>
      </section>
    );
  }
  if (r.status !== "done") return null;
  const text = (loaded ?? [])
    .map((l) => (l.title ? `## ${l.title}\n\n${valueToText(l.value)}` : valueToText(l.value)))
    .join("\n\n");
  const flash = (m: string) => {
    setNote(m);
    setTimeout(() => setNote(null), 2000);
  };
  return (
    <section className="run-card result print-result" aria-label="Result">
      <div className="print-only">
        <h1>{name}</h1>
        <p>
          {pipelineTitle(r.flow)} · {formatTime(r.updated_at)}
        </p>
      </div>
      <div className="row result-tools">
        <h3>Result</h3>
        <span className="spacer" />
        {loaded && text && (
          <>
            {note && <span className="small muted" role="status">{note}</span>}
            <button type="button" onClick={async () => flash((await copyText(plainText(text))) ? "Copied" : "Couldn't copy")}>
              <Icon name="copy" /> Copy
            </button>
            <SaveMenu name={name} text={text} values={loaded.map((l) => l.value)} />
            {canPrint() && (
              <button type="button" onClick={() => window.print()} title="Print, or save as PDF in the print window">
                <Icon name="print" /> Print or save as PDF
              </button>
            )}
          </>
        )}
      </div>
      {wasCut(sources) && <Incomplete />}
      <Deliveries detail={detail} />
      {!sources.length && <p className="muted">The run finished without an output to show.</p>}
      {error && <p className="issue">{error}</p>}
      {sources.length > 0 && !loaded && !error && <p className="muted">Loading…</p>}
      {loaded?.map((l, i) => (
        <div key={i} className="result-part">
          {l.title && <h4>{l.title}</h4>}
          <ValueView value={l.value} label={l.title || "Table"} copyable />
          {l.truncated && <p className="muted small">Only the first 1 MiB is shown.</p>}
          <EditedBy detail={detail} node={l.node} />
        </div>
      ))}
      {loaded && detail.changes && <AskChanges key={r.id} runId={r.id} changes={detail.changes} />}
    </section>
  );
}

/** A waiting gate's question with Approve / Reject and an optional comment. With `output`, the
 * step output being approved shows in full (collapsible when long). After a decision the box
 * goes at once, a confirmation shows, and every view of the runs reloads. */
export function GateDecision({
  runId,
  runLabel,
  gate,
  output,
  onDone,
  lead,
  changes,
  editable,
  cut,
}: {
  runId: string;
  /** "summarize #2", for the confirmation */
  runLabel?: string;
  gate: WaitingGate;
  output?: GateOutput[] | null;
  /** what can be corrected here: step -> hash of its output (the run's `editable`) */
  editable?: Record<string, string>;
  onDone: () => void;
  /** the end of the output is missing (`wasCut`) */
  cut?: boolean;
  /** the first thing on the run page */
  lead?: boolean;
  /** set: "Ask for changes" is possible (the run's `changes`) */
  changes?: Changes | null;
}) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState<"approve" | "reject" | "change" | null>(null);
  const box = useRef<HTMLInputElement>(null);
  const [decided, setDecided] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const decide = async (approve: boolean) => {
    if (approve && drafts && hasBadNumber(drafts)) return setError("One of the numbers isn't a number.");
    setBusy(approve ? "approve" : "reject");
    setError(null);
    try {
      await (approve ? api.approve(runId, gate.node, comment.trim(), edits) : api.reject(runId, gate.node, comment.trim()));
      setComment("");
      setDecided(true);
      const after = approve ? await statusAfter(() => api.run(runId)) : null;
      toast(decisionToast(approve, runLabel ?? "the run", gate.node, after), approve ? "done" : "neutral");
      runsChanged();
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  const [drafts, setDrafts] = useState<Record<string, unknown> | null>(null); // hash -> corrected value
  const parts = (output ?? []).filter((p): p is Loaded => "hash" in p && !(p as Loaded).truncated && editable?.[(p as Loaded).node] === (p as Loaded).hash);
  const edits = drafts ? changedParts(parts, drafts) : undefined;
  const change = async () => {
    if (!comment.trim()) {
      setError("Write what should change first.");
      box.current?.focus();
      return;
    }
    setBusy("change");
    setError(await askForChanges(runId, comment, gate.node));
    setBusy(null);
  };
  if (decided) return null;
  return (
    <div className={lead ? "run-card gate-decision" : "gate-decision"} role="group" aria-label={`Approval for ${gate.node}`}>
      <div className="gate-head">
        <Icon name="gate" />
        <strong>Waiting for your approval</strong>
        <span className="muted small">at step {fieldLabel(gate.node)}</span>
      </div>
      <Markdown className="gate-prompt" text={gate.prompt} />
      {cut && !edits && <Incomplete />}
      {drafts ? (
        <>
          <div className="row output-head">
            <span className="small muted">What you approve is what the next steps use. The AI's version is kept.</span>
            <span className="spacer" />
            <button type="button" className="link" disabled={busy !== null} onClick={() => setDrafts(null)}>
              Discard my edits
            </button>
          </div>
          {parts.map((p) => (
            <EditOutput key={p.hash} title={p.title} was={p.value} value={drafts[p.hash]} onChange={(v) => setDrafts({ ...drafts, [p.hash]: v })} />
          ))}
        </>
      ) : (
        output && output.length > 0 && <GateOutputView parts={output} whole={lead} />
      )}
      {!drafts && parts.length > 0 && (
        <div className="row">
          <button type="button" onClick={() => setDrafts(Object.fromEntries(parts.map((p) => [p.hash, p.value])))}>
            <Icon name="edit" /> Edit
          </button>
        </div>
      )}
      <div className="row">
        <input
          ref={box}
          className="gate-comment"
          value={comment}
          placeholder={changes ? "What should change, or a note" : "Reason or note (optional)"}
          aria-label={changes ? "What should change, or a note" : "Reason or note (optional)"}
          onChange={(e) => setComment(e.target.value)}
        />
        <button type="button" className="danger" disabled={busy !== null} onClick={() => void decide(false)}>
          {busy === "reject" ? "Rejecting…" : "Reject"}
        </button>
        {changes && !edits && (
          <button type="button" disabled={busy !== null} onClick={() => void change()} title="The AI changes this result in a new run, and asks you again">
            {busy === "change" ? "Starting…" : "Ask for changes"}
          </button>
        )}
        <button type="button" className="primary" disabled={busy !== null} onClick={() => void decide(true)}>
          {busy === "approve" ? "Approving…" : edits ? "Approve with my edits" : "Approve"}
        </button>
      </div>
      {changes && againSentence(changes) && <p className="small muted">If you ask for changes: {againSentence(changes)}</p>}
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function Incomplete() {
  return (
    <p>
      <Status s="needs-review">Incomplete</Status> The AI reached its length limit, so the end is missing.
    </p>
  );
}

export interface GateOutput extends Partial<Pick<Loaded, "node" | "hash" | "truncated">> {
  title: string;
  value: unknown;
}

/** The output a gate asks about, every field in the order its step declared. Long output starts
 * folded to a few lines, with "Show all"; `whole` (the page is about this decision) folds only a
 * very long one. */
function GateOutputView({ parts, whole = false }: { parts: GateOutput[]; whole?: boolean }) {
  const text = parts.map((p) => valueToText(p.value)).join("\n\n");
  const long = whole ? text.length > WHOLE_MAX : gateOutputIsLong(text);
  const id = useId();
  const [open, setOpen] = useState(!long);
  return (
    <div className={`gate-output ${open ? "" : "folded"}`}>
      <div className="gate-output-body" id={id}>
        {parts.map((p, i) => (
          <div key={i} className="result-part">
            {p.title && <h4>{p.title}</h4>}
            <ValueView value={p.value} label={p.title || "Table"} />
          </div>
        ))}
      </div>
      {long && (
        <button type="button" className="link" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)}>
          {open ? "Show less" : "Show all"}
        </button>
      )}
    </div>
  );
}

const WHOLE_MAX = 12_000; // about four pages

/** Output long enough to fold: more than 12 lines or 900 characters. */
export function gateOutputIsLong(text: string): boolean {
  return text.length > 900 || text.split("\n").length > 12;
}

/** The outputs of the steps that feed a waiting gate (what the person is approving), loaded
 * and ordered as the steps declared them. */
export function useGateOutput(detail: RunDetail, gate: WaitingGate): GateOutput[] | null {
  return useParts(detail, gateInputs(detail, gate.node));
}
