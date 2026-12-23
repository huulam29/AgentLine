// Two runs side by side (phase 90): one sentence on what differs, then the result and the input
// part by part with the differing words marked, time and cost, and the pipeline version.
import { useEffect, useState } from "react";
import { api } from "../api";
import {
  factRows,
  inOrder,
  pairFields,
  pairInputs,
  pairVersions,
  summarySentence,
  versionAt,
  wordDiff,
  type Compared,
  type Commit,
  type FieldPair,
  type Part,
  type Piece,
} from "../lib/compare";
import { feedbackApi, type RunMetrics } from "../lib/feedback";
import { gateInputs, resultSources, runRejection, shownStatus } from "../lib/result";
import { runLabel, runTitle } from "../lib/runList";
import { formatTime } from "../lib/runs";
import type { RunDetail } from "../types";
import { DiffView } from "./DiffView";
import { Status } from "./Icon";
import { loadParts } from "./RunResult";
import "../styles/compare.css";

interface FileChange {
  path: string;
  a: string | null;
  b: string | null;
}

interface Read extends Compared {
  files: FileChange[];
}

/** What a run made; for a rejected one, what was rejected. */
async function madeBy(d: RunDetail): Promise<Part[]> {
  const gate = runRejection(d)?.node;
  const from = d.run.status === "done" ? resultSources(d) : gate ? gateInputs(d, gate) : [];
  return loadParts(d, from);
}

/** The saved versions, or none when the pipeline has no history (or is gone). */
async function commitsOf(d: RunDetail): Promise<Commit[]> {
  try {
    return (await api.history(d.pipeline?.name ?? d.run.flow)).commits;
  } catch {
    return [];
  }
}

async function read(x: string, y: string): Promise<Read> {
  const [a, b] = inOrder(...((await Promise.all([api.run(x), api.run(y)])) as [RunDetail, RunDetail]));
  const metrics = (d: RunDetail): Promise<RunMetrics | null> => feedbackApi.metrics(d.run.id).catch(() => null);
  const samePipeline = a.run.flow === b.run.flow;
  const [madeA, madeB, metricsA, metricsB, commits] = await Promise.all([
    madeBy(a),
    madeBy(b),
    metrics(a),
    metrics(b),
    samePipeline ? commitsOf(b) : Promise.resolve([]),
  ]);
  const [va, vb] = [versionAt(commits, a.run.created_at), versionAt(commits, b.run.created_at)];
  let files: FileChange[] = [];
  let changed: number | null = null;
  if (va && vb && va.commit !== vb.commit) {
    try {
      files = (await api.historyCompare(b.pipeline?.name ?? b.run.flow, va.commit, vb.commit)).files;
      changed = files.length;
    } catch {
      // the versions are named without what changed
    }
  }
  return {
    a,
    b,
    input: pairInputs(a.run.payload, b.run.payload),
    result: pairFields(madeA, madeB),
    metricsA,
    metricsB,
    version: pairVersions(va, vb, a.run.flow_hash === b.run.flow_hash, changed),
    files,
  };
}

export function ComparePage({ a, b }: { a: string; b: string }) {
  const [got, setGot] = useState<Read | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    read(a, b)
      .then((r) => live && setGot(r))
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [a, b]);
  return (
    <div className="page">
      <div className="page-body home compare">
        <h1>Compare two runs</h1>
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        {!got && !error && <p className="muted">Loading…</p>}
        {got && <Comparison c={got} />}
      </div>
    </div>
  );
}

function Comparison({ c }: { c: Read }) {
  const facts = factRows(c.metricsA, c.metricsB);
  return (
    <>
      <p className="compare-says">{summarySentence(c)}</p>
      <div className="compare-sides">
        <Side d={c.a} name="Earlier run" />
        <Side d={c.b} name="Later run" />
      </div>
      <Fields title="Result" fields={c.result} none="Neither run has a result." />
      <Fields title="Input" fields={c.input} none="Neither run was given anything." />
      <section>
        <h2>Time and cost</h2>
        <table className="table compare-facts">
          <thead>
            <tr>
              <td />
              <th scope="col">Earlier run</th>
              <th scope="col">Later run</th>
            </tr>
          </thead>
          <tbody>
            {facts.map((f) => (
              <tr key={f.label} className={f.a !== f.b ? "differs" : undefined}>
                <th scope="row">{f.label}</th>
                <td>{f.a}</td>
                <td>{f.b}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {c.a.run.flow === c.b.run.flow && (
        <section>
          <h2>The pipeline</h2>
          <p>{c.version.words}</p>
          {c.files.length > 0 && (
            <details className="run-fold">
              <summary>Show what changed in it</summary>
              {c.files.map((f) => (
                <div key={f.path} className="compare-field">
                  <h3>
                    <code>{f.path}</code>
                    {f.a === null && <span className="muted small">new</span>}
                    {f.b === null && <span className="muted small">removed</span>}
                  </h3>
                  <DiffView before={f.a ?? ""} after={f.b ?? ""} />
                </div>
              ))}
            </details>
          )}
        </section>
      )}
    </>
  );
}

function Side({ d, name }: { d: RunDetail; name: string }) {
  return (
    <section className="compare-run" aria-label={name}>
      <span className="small muted">{name}</span>
      <a href={`#/runs/${encodeURIComponent(d.run.id)}`}>{runTitle(d.run)}</a>
      <span className="small muted">
        {[d.run.title && runLabel(d.run), formatTime(d.run.created_at)].filter(Boolean).join(" · ")}
      </span>
      <Status s={shownStatus(d)} />
    </section>
  );
}

function Fields({ title, fields, none }: { title: string; fields: FieldPair[]; none: string }) {
  const same = fields.filter((f) => f.kind === "same");
  const differ = fields.filter((f) => f.kind !== "same");
  return (
    <section>
      <h2>{title}</h2>
      {!fields.length && <p className="muted">{none}</p>}
      {fields.length > 0 && !differ.length && <p>The same in both runs.</p>}
      {differ.map((f) => (
        <FieldView key={f.key} f={f} />
      ))}
      {same.length > 0 && (
        <details className="run-fold">
          <summary>
            {differ.length ? `The same in both: ${same.map((f) => f.label).join(", ")}` : `Show the ${title.toLowerCase()}`}
          </summary>
          {same.map((f) => (
            <FieldView key={f.key} f={f} />
          ))}
        </details>
      )}
    </section>
  );
}

function FieldView({ f }: { f: FieldPair }) {
  const d = f.kind === "changed" ? wordDiff(f.a, f.b) : null;
  const plain = (text: string): Piece[] => [{ text, only: false }];
  const showing = d && !d.rewritten;
  return (
    <div className="compare-field">
      <h3>
        {f.label}
        {d?.rewritten && <span className="muted small">Written differently throughout</span>}
      </h3>
      <div className="compare-pair">
        {f.kind === "same" ? (
          <div className="compare-text whole">{f.a}</div>
        ) : (
          <>
            <Text side="Earlier run" pieces={showing ? d.a : plain(f.a)} />
            <Text side="Later run" pieces={showing ? d.b : plain(f.b)} />
          </>
        )}
      </div>
    </div>
  );
}

function Text({ side, pieces }: { side: string; pieces: Piece[] }) {
  const empty = !pieces.some((p) => p.text);
  return (
    <div>
      <span className="compare-side-name">{side}</span>
      <div className="compare-text" role="group" aria-label={side}>
        {empty ? <span className="muted">Not there</span> : pieces.map((p, i) => (p.only ? <mark key={i}>{p.text}</mark> : <span key={i}>{p.text}</span>))}
      </div>
    </div>
  );
}
