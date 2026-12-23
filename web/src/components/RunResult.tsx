// What a run came to, for people (phase 56): the Result of a finished run (readable, with
// Copy and Save), the step a failed run stopped at, and Approve / Reject for a waiting gate.
import { useEffect, useState } from "react";
import { ApiError, api } from "../api";
import { copyText } from "../lib/clipboard";
import { plainText } from "../lib/exports";
import {
  gateInputs,
  inDeclaredOrder,
  outputShape,
  partTitles,
  rejectionSentence,
  resultSources,
  runFailure,
  runRejection,
  valueToText,
  type ResultSource,
  type WaitingGate,
} from "../lib/result";
import { decisionToast, runsChanged, statusAfter, toast } from "../lib/live";
import { asTable, type DataTable } from "../lib/table";
import { fieldLabel } from "../lib/words";
import type { ArtifactValue, RunDetail } from "../types";
import { Deliveries } from "./Deliveries";
import { Icon } from "./Icon";
import { Markdown, TableBox } from "./Markdown";
import { SaveMenu } from "./SaveMenu";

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
              <td key={n} data-label={fieldLabel(table.keys[n])}>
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
  title: string;
  value: unknown;
  truncated: boolean;
}

function readable(a: ArtifactValue): unknown {
  if (a.encoding === "base64") return `(a file: ${a.media_type}, ${a.size} bytes)`;
  return a.value;
}

/** The outputs of some steps, titled and in the order the steps declared their fields. */
function loadParts(detail: RunDetail, sources: ResultSource[]): Promise<Loaded[]> {
  const items = sources.flatMap((s) => s.items.map((it) => ({ node: s.node, name: it.name, hash: it.hash })));
  const titles = partTitles(items);
  return Promise.all(
    items.map(async (it, i) => {
      const a = await api.artifact(it.hash);
      return { title: titles[i], value: inDeclaredOrder(readable(a), outputShape(detail, it.node)), truncated: a.truncated };
    }),
  );
}

/** The Result of a finished run, or why a failed one stopped. */
export function RunResult({ detail, name, onPickNode }: { detail: RunDetail; name: string; onPickNode: (id: string) => void }) {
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
  if (rejection) {
    return (
      <section className="panel result result-rejected" aria-label="Result">
        <h3>
          <Icon name="ban" /> Rejected
        </h3>
        <p>{rejectionSentence(rejection)}</p>
        {rejection.node && (
          <p className="small muted">
            See what was rejected:{" "}
            <button type="button" className="link mono" onClick={() => onPickNode(rejection.node!)}>
              {rejection.node}
            </button>
          </p>
        )}
      </section>
    );
  }
  if (r.status === "dead") {
    const f = runFailure(detail);
    if (!f) return null;
    return (
      <section className="panel result result-failed" aria-label="Result">
        <h3>
          <Icon name="alert" /> The run failed
        </h3>
        <p>
          {f.node ? (
            <>
              It stopped at step{" "}
              <button type="button" className="link mono" onClick={() => onPickNode(f.node!)}>
                {f.node}
              </button>
              . {f.sentence}
            </>
          ) : (
            f.sentence
          )}
        </p>
        {f.technical && f.technical !== f.sentence && (
          <details>
            <summary className="small muted">Technical details</summary>
            <pre className="mono small">{f.technical}</pre>
          </details>
        )}
      </section>
    );
  }
  if (r.status === "cancelled") {
    return (
      <section className="panel result" aria-label="Result">
        <h3>Result</h3>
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
    <section className="panel result" aria-label="Result">
      <div className="row">
        <h3>Result</h3>
        <span className="spacer" />
        {loaded && text && (
          <>
            {note && <span className="small muted" role="status">{note}</span>}
            <button type="button" onClick={async () => flash((await copyText(plainText(text))) ? "Copied" : "Couldn't copy")}>
              <Icon name="copy" /> Copy
            </button>
            <SaveMenu name={name} text={text} values={loaded.map((l) => l.value)} />
          </>
        )}
      </div>
      <Deliveries detail={detail} />
      {!sources.length && <p className="muted">The run finished without an output to show.</p>}
      {error && <p className="issue">{error}</p>}
      {sources.length > 0 && !loaded && !error && <p className="muted">Loading…</p>}
      {loaded?.map((l, i) => (
        <div key={i} className="result-part">
          {l.title && <h4>{l.title}</h4>}
          <ValueView value={l.value} label={l.title || "Table"} copyable />
          {l.truncated && <p className="muted small">Only the first 1 MiB is shown.</p>}
        </div>
      ))}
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
  banner,
}: {
  runId: string;
  /** "summarize #2", for the confirmation */
  runLabel?: string;
  gate: WaitingGate;
  output?: GateOutput[] | null;
  onDone: () => void;
  banner?: boolean;
}) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [decided, setDecided] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const decide = async (approve: boolean) => {
    setBusy(approve ? "approve" : "reject");
    setError(null);
    try {
      await (approve ? api.approve : api.reject)(runId, gate.node, comment.trim());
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
  if (decided) return null;
  return (
    <div className={banner ? "banner banner-warn gate-decision" : "gate-decision"} role="group" aria-label={`Approval for ${gate.node}`}>
      <div className="gate-head">
        <Icon name="gate" />
        <strong>Waiting for your approval</strong>
        <span className="muted small">at step {gate.node}</span>
      </div>
      <Markdown className="gate-prompt" text={gate.prompt} />
      {output && output.length > 0 && <GateOutputView parts={output} />}
      <div className="row">
        <input
          className="gate-comment"
          value={comment}
          placeholder="Reason or note (optional)"
          aria-label="Reason or note (optional)"
          onChange={(e) => setComment(e.target.value)}
        />
        <button type="button" className="danger" disabled={busy !== null} onClick={() => void decide(false)}>
          {busy === "reject" ? "Rejecting…" : "Reject"}
        </button>
        <button type="button" className="primary" disabled={busy !== null} onClick={() => void decide(true)}>
          {busy === "approve" ? "Approving…" : "Approve"}
        </button>
      </div>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export interface GateOutput {
  title: string;
  value: unknown;
}

/** The output a gate asks about, every field in the order its step declared. Long output starts
 * folded to a few lines, with "Show all". */
function GateOutputView({ parts }: { parts: GateOutput[] }) {
  const text = parts.map((p) => valueToText(p.value)).join("\n\n");
  const long = gateOutputIsLong(text);
  const [open, setOpen] = useState(!long);
  return (
    <div className={`gate-output ${open ? "" : "folded"}`}>
      <div className="gate-output-body" id="gate-output">
        {parts.map((p, i) => (
          <div key={i} className="result-part">
            {p.title && <h4>{p.title}</h4>}
            <ValueView value={p.value} label={p.title || "Table"} />
          </div>
        ))}
      </div>
      {long && (
        <button type="button" className="link" aria-expanded={open} aria-controls="gate-output" onClick={() => setOpen((o) => !o)}>
          {open ? "Show less" : "Show all"}
        </button>
      )}
    </div>
  );
}

/** Output long enough to fold: more than 12 lines or 900 characters. */
export function gateOutputIsLong(text: string): boolean {
  return text.length > 900 || text.split("\n").length > 12;
}

/** The outputs of the steps that feed a waiting gate (what the person is approving), loaded
 * and ordered as the steps declared them. */
export function useGateOutput(detail: RunDetail, gate: WaitingGate | undefined): GateOutput[] | null {
  const sources = gate ? gateInputs(detail, gate.node) : [];
  const hashes = sources.flatMap((s) => s.items.map((i) => i.hash)).join(",");
  const [loaded, setLoaded] = useState<GateOutput[] | null>(null);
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
