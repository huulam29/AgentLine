// Try one AI step without running the pipeline (spec 018; agentline/trystep.py): the values it
// reads, filled in from an earlier run, its instructions, and what it answers.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, type StepInputs, type StepTrial } from "../api";
import { formatTime } from "../lib/runs";
import { listWords } from "../lib/words";
import { Icon } from "./Icon";
import { ValueView } from "./RunResult";
import { JsonField } from "./fields";
import "../styles/step-edit.css";

export interface TryStepProps {
  title: string;
  /** the pipeline as it is in the editor, unsaved edits included */
  current: () => Promise<{ pipeline: string; source: string; files: Record<string, string>; node: string }>;
  /** a value's name in words: "What Summarize made" */
  nameOf: (name: string) => string;
  /** the Instructions box, shared with the inspector */
  children: React.ReactNode;
  onClose: () => void;
}

const errText = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : String(e));

export function TryStepDialog({ title, current, nameOf, children, onClose }: TryStepProps) {
  const [info, setInfo] = useState<StepInputs | null>(null);
  const [values, setValues] = useState<Record<string, unknown>>({});
  const [tries, setTries] = useState<StepTrial[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cur = useRef(current);
  cur.current = current;
  const open = useRef(true);
  useEffect(() => () => void (open.current = false), []);

  const load = useCallback(async (run?: string) => {
    setError(null);
    try {
      const r = await api.tryInputs({ ...(await cur.current()), run });
      if (!open.current) return;
      setInfo(r);
      setValues(Object.fromEntries(r.reads.map((x) => [x.name, x.value])));
    } catch (e) {
      if (open.current) setError(errText(e));
    }
  }, []);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && !busy && onClose();
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [busy, onClose]);

  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.tryStep({ ...(await cur.current()), inputs: values });
      if (open.current) setTries((t) => [r, ...t].slice(0, 4));
    } catch (e) {
      if (open.current) setError(errText(e));
    } finally {
      if (open.current) setBusy(false);
    }
  };
  const [last, ...earlier] = tries;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="try-title">
      <div className="modal wide try-step">
        <h2 id="try-title">Try {title}</h2>
        <p className="muted small">Runs only this step, once, with your AI tool. No other step runs and no run is recorded.</p>
        {info?.problem ? (
          <p className="issue">{info.problem}</p>
        ) : (
          <div className="try-body">
            <div className="try-in">
              <h3>Instructions</h3>
              {children}
              <div className="row">
                <h3>What it gets</h3>
                <span className="spacer" />
                {info && info.runs.length > 0 && (
                  <select
                    aria-label="Use the values of a run"
                    value={info.from_run ?? ""}
                    onChange={(e) => void load(e.target.value)}
                  >
                    {!info.from_run && <option value="">Type your own</option>}
                    {info.runs.map((r) => (
                      <option key={r.id} value={r.id}>
                        From the run of {formatTime(r.created_at)}
                        {r.complete ? "" : " (part of it)"}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              {!info && !error && <p className="muted">Loading…</p>}
              {info?.reads.length === 0 && <p className="muted small">Nothing: this step only follows its instructions.</p>}
              {info?.reads.map((r) => (
                <ValueInput key={`${r.name}:${info.from_run}`} label={nameOf(r.name)} value={values[r.name]} onChange={(v) => setValues((vs) => ({ ...vs, [r.name]: v }))} />
              ))}
              {info && info.tools.length > 0 && (
                <p className="help">This step may use tools on this computer ({listWords(info.tools)}). A try uses them for real.</p>
              )}
              {info && info.mcp_off.length > 0 && <p className="help">Turned off while trying: {listWords(info.mcp_off)}.</p>}
            </div>
            <div className="try-out" aria-live="polite">
              <h3>What it answers</h3>
              {busy ? <p className="muted">Working on it…</p> : !last && !error && <p className="muted small">Press Try it to see the answer here.</p>}
              {error && (
                <p className="issue" role="alert">
                  {error}
                </p>
              )}
              {last && <Trial t={last} />}
              {earlier.length > 0 && (
                <details>
                  <summary className="small muted">Earlier tries ({earlier.length})</summary>
                  {earlier.map((t, i) => (
                    <Trial key={tries.length - i} t={t} />
                  ))}
                </details>
              )}
            </div>
          </div>
        )}
        <div className="modal-foot row">
          <button type="button" onClick={onClose} disabled={busy}>
            Close
          </button>
          {!info?.problem && (
            <button type="button" className="primary" onClick={() => void go()} disabled={busy || !info}>
              {busy ? "Trying…" : tries.length ? "Try again" : "Try it"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function Trial({ t }: { t: StepTrial }) {
  return (
    <section className="trial">
      {t.error ? (
        <p className="issue">
          <Icon name="alert" /> {t.error}
        </p>
      ) : (
        <ValueView value={t.output} />
      )}
      {t.schema_errors.length > 0 && (
        <p className="issue small">
          <Icon name="alert" /> It didn't fill in the output fields as asked, so in a run this step would be tried again: {t.schema_errors.join("; ")}
        </p>
      )}
      <p className="muted small">
        {t.seconds} s{t.cost_usd > 0 && ` · $${t.cost_usd < 0.01 ? t.cost_usd.toFixed(4) : t.cost_usd.toFixed(2)}`}
        {t.notes.length > 0 && ` · ${t.notes.join("; ")}`}
      </p>
    </section>
  );
}

const flat = (v: unknown) => v === null || ["string", "number", "boolean"].includes(typeof v) || (Array.isArray(v) && v.every((x) => typeof x === "string"));

/** One value a step reads: text, a small form for named fields, or JSON for anything deeper. */
function ValueInput({ label, value, onChange }: { label: string; value: unknown; onChange: (v: unknown) => void }) {
  const isForm = !!value && typeof value === "object" && !Array.isArray(value) && Object.values(value).every(flat) && Object.keys(value).length > 0;
  const entries = isForm ? Object.entries(value as Record<string, unknown>) : [];
  if (isForm && entries.length === 1 && typeof entries[0][1] === "string")
    return <TextInput label={label} value={entries[0][1]} onChange={(v) => onChange({ [entries[0][0]]: v })} />;
  if (isForm)
    return (
      <fieldset className="group">
        <legend>{label}</legend>
        {entries.map(([k, v]) => (
          <TextInput key={k} label={k.replace(/[_-]+/g, " ")} value={v} onChange={(x) => onChange({ ...(value as object), [k]: x })} />
        ))}
      </fieldset>
    );
  if (typeof value === "string" || value == null) return <TextInput label={label} value={value ?? ""} onChange={onChange} />;
  return (
    <div className="field" role="group" aria-label={label}>
      <span className="field-name">{label}</span>
      <JsonField value={value} onChange={onChange} />
    </div>
  );
}

function TextInput({ label, value, onChange }: { label: string; value: unknown; onChange: (v: unknown) => void }) {
  const list = Array.isArray(value);
  // a list is edited as lines; blank lines stay while typing and go when it's used
  const [text, setText] = useState(list ? value.join("\n") : String(value ?? ""));
  if (typeof value === "boolean")
    return (
      <label className="small">
        <input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} /> {label}
      </label>
    );
  const set = (t: string) => {
    setText(t);
    if (list) onChange(t.split("\n").filter((x) => x.trim()));
    else if (typeof value === "number") onChange(t.trim() !== "" && Number.isFinite(Number(t)) ? Number(t) : value);
    else onChange(t);
  };
  return (
    <label className="field">
      <span className="field-name try-label">
        {label}
        {list && <span className="muted">(one per line)</span>}
      </span>
      <textarea rows={Math.min(8, Math.max(typeof value === "number" ? 1 : 2, Math.ceil(text.length / 60), text.split("\n").length))} value={text} onChange={(e) => set(e.target.value)} />
    </label>
  );
}
