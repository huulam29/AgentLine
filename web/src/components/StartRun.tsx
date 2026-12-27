// Start a run: pick a pipeline, give its input (JSON from a template, text, or a first chat
// message: the pipeline's start point, src/agentline/pipeline/start.py), go.
import { pipelineTitle } from "../lib/titles";
import { runsChanged } from "../lib/live";
import { useEffect, useId, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { startBody } from "../lib/start";
import { START_WITH, seeded, takeSeed } from "../lib/startWith";
import {
  emptyLabels,
  hasExample,
  parsePayloadText,
  payloadFrom,
  startForm,
  unanswered,
  unansweredError,
  valuesFrom,
  withExample,
  type FormField,
  type FormValues,
} from "../lib/startForm";
import type { FileText } from "../lib/files";
import { handFiles } from "../lib/lists";
import { usualLine } from "../lib/usual";
import type { StartInfo, StartInput } from "../types";
import { LongText } from "./FileText";
import { Icon } from "./Icon";
import { PreflightIssues, needsSetup } from "./Preflight";

const START_PIPELINE_KEY = "agentline.startPipeline";
const START_EXAMPLE_KEY = "agentline.startExample";

/** The pipeline the next Start run dialog opens with (a pipeline card's Run button). */
export function rememberStartPipeline(name: string): void {
  sessionStorage.setItem(START_PIPELINE_KEY, name);
}

/** Opens Start a run for `name` with the pipeline's own example filled in (the gallery's "Try it
 * with an example", the Chat's use_template). */
export function tryWithExample(name: string): void {
  rememberStartPipeline(name);
  sessionStorage.setItem(START_EXAMPLE_KEY, name);
  window.location.hash = "/runs/new";
}

function take(key: string): string {
  const v = sessionStorage.getItem(key) ?? "";
  sessionStorage.removeItem(key);
  return v;
}

/** Opens the dialog for #/runs/new (a pipeline's Run button, the gallery's example, the command
 * palette, the Mac app's File > Start Run…). App.tsx holds it, so it also works on a phone, where
 * the run list with its own button starts out folded. */
export function StartRunHost({ onStarted }: { onStarted: (runId: string) => void }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => {
      if (window.location.hash !== "#/runs/new") return;
      setOpen(true);
      window.location.replace("#/runs");
    };
    const here = () => setOpen(true);
    on();
    window.addEventListener("hashchange", on);
    window.addEventListener(START_WITH, here);
    return () => {
      window.removeEventListener("hashchange", on);
      window.removeEventListener(START_WITH, here);
    };
  }, []);
  if (!open) return null;
  return (
    <StartRunDialog
      onClose={() => setOpen(false)}
      onStarted={(id) => {
        setOpen(false);
        onStarted(id);
      }}
    />
  );
}

export function StartRunButton({ onStarted }: { onStarted: (runId: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="primary" title="Start a run of a pipeline" onClick={() => setOpen(true)}>
        Start run
      </button>
      {open && (
        <StartRunDialog
          onClose={() => setOpen(false)}
          onStarted={(id) => {
            setOpen(false);
            onStarted(id);
          }}
        />
      )}
    </>
  );
}

const INPUT_HELP: Record<StartInput, string> = {
  json: "Fill in what the pipeline needs to start.",
  text: "",
  chat: "Say what you need. The gatekeeper asks follow-ups here before the pipeline starts, then stays in the run's Conversation.",
};

export function StartRunDialog({ onClose, onStarted }: { onClose: () => void; onStarted: (id: string) => void }) {
  // Back, or a link opened from elsewhere, leaves the page this dialog was opened on. One listener
  // for as long as it is open: the page redraws during the event, and one added then isn't called.
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const on = () => {
      if (!window.location.hash.startsWith("#/runs")) close.current();
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const [seed, setSeed] = useState(takeSeed); // answers or a result this window opens with
  const [said, setSaid] = useState<{ note: string; ok: boolean } | null>(null);
  const [pipelines, setPipelines] = useState<string[]>([]);
  const [pipeline, setPipeline] = useState("");
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [text, setText] = useState(""); // the first chat message, or the JSON in "Edit as JSON"
  const [fields, setFields] = useState<FormField[]>([]);
  const [values, setValues] = useState<FormValues>({});
  const [base, setBase] = useState<Record<string, unknown>>({});
  const [before, setBefore] = useState<FormValues | null>(null); // the answers before the example
  const [formKey, setFormKey] = useState(0); // a new form forgets the files of the last one
  const [asJson, setAsJson] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api
      .status()
      .then((s) => {
        setPipelines(s.pipelines);
        const remembered = take(START_PIPELINE_KEY);
        const wanted = seed ? (seed.pipeline ?? "") : remembered;
        const known = s.pipelines.includes(wanted);
        if (seed?.pipeline && !known) setError(`"${pipelineTitle(seed.pipeline)}" isn't there any more. Pick another pipeline.`);
        setPipeline((p) => p || (known ? wanted : "") || (seed ? "" : s.pipelines[0]) || "");
      })
      .catch((e) => setError(String((e as Error).message)));
  }, []);
  useEffect(() => {
    if (!pipeline) return;
    let live = true;
    setInfo(null);
    setError(null);
    setMissing([]);
    const use = (i: StartInfo) => {
      if (!live) return;
      const f = startForm(i);
      const example = take(START_EXAMPLE_KEY) === pipeline && hasExample(f.fields);
      setInfo(i);
      setFields(f.fields);
      setValues(example ? withExample(f.fields, f.values) : f.values);
      setBefore(example ? f.values : null);
      setBase(f.base);
      setFormKey((k) => k + 1);
      setAsJson(false);
      setText("");
      setSaid(null);
      if (seed && (!seed.pipeline || seed.pipeline === pipeline)) {
        const s = seeded(i, seed);
        setValues(s.values);
        setBase(s.base);
        setText(s.message);
        setSaid(s);
      }
    };
    api
      .startInfo(pipeline)
      .then(use)
      .catch(() => use({ node: null, input: "json", template: {}, fields: [] }));
    return () => {
      live = false;
    };
  }, [pipeline, seed]);
  const input: StartInput = info?.input ?? "json";
  const described = !!info?.form?.length; // a form in plain words: nobody needs its JSON
  const setup = needsSetup(info?.setup) ? info?.setup : undefined; // what a start would refuse
  const toggleJson = () => {
    setError(null);
    if (!asJson) {
      const r = payloadFrom(fields, values, base);
      if ("error" in r) return setError(r.error);
      setText(JSON.stringify(r.payload, null, 2));
      setAsJson(true);
    } else {
      const r = parsePayloadText(text);
      if ("error" in r) return setError(r.error);
      setValues(valuesFrom(fields, r.payload));
      setBase(r.payload);
      setAsJson(false);
    }
  };
  const body = ():
    | { payload: Record<string, unknown> }
    | { text: string }
    | { error: string } => {
    if (input === "chat") return startBody(input, text);
    if (asJson) return parsePayloadText(text);
    const open = unanswered(fields, values);
    setMissing(open.map((f) => f.key));
    if (open.length) return { error: unansweredError(open) };
    if (input === "text") return startBody(input, String(values.text ?? ""));
    return payloadFrom(fields, values, base);
  };
  const empty = input === "json" && !asJson ? emptyLabels(fields, values) : [];
  const example = () => {
    setError(null);
    setMissing([]);
    setFormKey((k) => k + 1);
    if (before) {
      setValues(before);
      setBefore(null);
    } else {
      setBefore(values);
      setValues(withExample(fields, values));
    }
  };
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="start-title">
      <form
        className="modal start-run"
        noValidate
        // a file dropped beside a box must not make the browser open it instead of this page
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => [...e.dataTransfer.types].includes("Files") && e.preventDefault()}
        onSubmit={async (e) => {
          e.preventDefault();
          const b = body();
          if ("error" in b) {
            setError(b.error);
            return;
          }
          setBusy(true);
          setError(null);
          try {
            const r = "text" in b ? await api.startRun(pipeline, null, b.text) : await api.startRun(pipeline, b.payload);
            runsChanged();
            onStarted(r.run_id);
          } catch (x) {
            setError(x instanceof ApiError ? x.message : String(x));
          } finally {
            setBusy(false);
          }
        }}
      >
        <h2 id="start-title">Start a run</h2>
        <label className="field">
          <span className="field-name">Pipeline</span>
          <select value={pipeline} onChange={(e) => setPipeline(e.target.value)}>
            {!pipeline && <option value="">Choose a pipeline</option>}
            {[...pipelines].sort((a, b) => pipelineTitle(a).localeCompare(pipelineTitle(b))).map((p) => (
              <option key={p} value={p}>
                {pipelineTitle(p)}
              </option>
            ))}
          </select>
        </label>
        {pipelines.length === 0 && (
          <p className="small muted">No pipelines are loaded by the engine yet. Save one in the editor: the engine picks it up right away.</p>
        )}
        {info && setup && (
          <PreflightIssues
            setup={setup}
            pipeline={pipelineTitle(pipeline)}
            recheck={async () => {
              const i = await api.startInfo(pipeline);
              if (!needsSetup(i.setup)) setInfo(i); // ready: the input form takes its place
              return i.setup ?? null;
            }}
          />
        )}
        {info && !setup && said && (
          <div className={`start-example ${said.ok ? "on" : ""}`}>
            <span role="status">{said.note}</span>
            <button type="button" className="link" onClick={() => setSeed(null)}>
              Start empty
            </button>
          </div>
        )}
        {info && !setup && input === "chat" && (
          <label className="field">
            <span className="field-name" id="start-input-name">
              Message
            </span>
            <textarea
              rows={5}
              value={text}
              aria-labelledby="start-input-name"
              aria-describedby={error ? "start-input-help start-error" : "start-input-help"}
              aria-invalid={error ? true : undefined}
              placeholder="What do you need?"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={submitOnCmdEnter}
            />
            <span className="help" id="start-input-help">
              {INPUT_HELP.chat}
            </span>
          </label>
        )}
        {info && !setup && input !== "chat" && (
          <div className="start-fields">
            {hasExample(fields) && !asJson && !said && (
              <div className={`start-example ${before ? "on" : ""}`}>
                <span>{before ? "This is an example. Press Start to see what you get." : "Not sure what to write?"}</span>
                <button type="button" className="link" onClick={example}>
                  {before ? "Clear the example" : "Fill in an example"}
                </button>
              </div>
            )}
            {input === "json" && !described && (
              <div className="row">
                <span className="help grow">{asJson ? "The run's input as JSON." : fields.length ? INPUT_HELP.json : "This pipeline doesn't ask for any input."}</span>
                <button type="button" className="link" onClick={toggleJson} aria-pressed={asJson}>
                  {asJson ? "Back to the form" : "Edit as JSON"}
                </button>
              </div>
            )}
            {asJson ? (
              <textarea
                className="mono"
                rows={Math.min(16, Math.max(5, text.split("\n").length + 1))}
                value={text}
                aria-label="input as JSON"
                spellCheck={false}
                onChange={(e) => setText(e.target.value)}
              />
            ) : (
              <StartForm
                key={formKey}
                fields={fields}
                values={values}
                missing={missing}
                onChange={(v) => {
                  setValues(v);
                  const still = missing.filter((k) => !String(v[k] ?? "").trim());
                  if (missing.length && !still.length) setError(null);
                  setMissing(still);
                }}
                onKeyDown={submitOnCmdEnter}
                onEach={(field, files) => {
                  handFiles({ pipeline, field, files, values });
                  window.location.hash = `/lists/new?pipeline=${encodeURIComponent(pipeline)}`;
                }}
              />
            )}
            {empty.length > 0 && <span className="help">Still empty: {empty.join(", ")}</span>}
          </div>
        )}
        {error && (
          <p className="issue" role="alert" id="start-error">
            {error}
          </p>
        )}
        {info?.usual && !setup && (
          <p className="help start-usual" title={`Going by its last ${info.usual.runs} finished runs, without the time they waited for someone`}>
            {usualLine(info.usual)}
          </p>
        )}
        <div className="modal-foot row">
          {info && !setup && input !== "chat" && (
            <a className="small start-list" href={`#/lists/new?pipeline=${encodeURIComponent(pipeline)}`}>
              Run it for a whole list
            </a>
          )}
          <button type="button" onClick={onClose} data-esc>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy || !pipeline || !info || !!setup}>
            {busy ? "Starting…" : input === "chat" ? "Send" : "Start"}
          </button>
        </div>
      </form>
    </div>
  );
}

function submitOnCmdEnter(e: React.KeyboardEvent<HTMLTextAreaElement>) {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    e.currentTarget.form?.requestSubmit();
  }
}

/** A pipeline's questions with their answers: used by Start a run, and by anything else that
 * needs a run's input. Get `fields` and the first `values` from `startForm(info)`, the payload
 * from `payloadFrom(fields, values, base)` (lib/startForm.ts). `missing`: keys to mark as open. */
export function StartForm({
  fields,
  values,
  onChange,
  onKeyDown,
  missing = [],
  onEach,
}: {
  fields: FormField[];
  values: FormValues;
  onChange: (values: FormValues) => void;
  onKeyDown?: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  missing?: string[];
  onEach?: (field: string, files: FileText[]) => void;
}) {
  return (
    <>
      {fields.map((f) => (
        <FieldInput
          key={f.key}
          field={f}
          value={values[f.key]}
          invalid={missing.includes(f.key)}
          onChange={(v) => onChange({ ...values, [f.key]: v })}
          onKeyDown={onKeyDown}
          onEach={onEach && ((files) => onEach(f.key, files))}
        />
      ))}
    </>
  );
}

const KIND_HELP: Partial<Record<FormField["kind"], string>> = {
  list: "One item per line.",
  json: "Advanced: a JSON value.",
};

export function FieldInput({
  field,
  value,
  onChange,
  onKeyDown,
  invalid,
  onEach,
}: {
  field: FormField;
  value: string | boolean | undefined;
  onChange: (v: string | boolean) => void;
  onKeyDown?: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  invalid?: boolean;
  onEach?: (files: FileText[]) => void;
}) {
  const id = useId();
  const help = field.help ?? KIND_HELP[field.kind];
  const helpId = help ? `${id}-help` : undefined;
  const helpLine = help && (
    <span className="help" id={helpId}>
      {help}
    </span>
  );
  if (field.kind === "boolean") {
    return (
      <div className="field start-check">
        <label>
          <input type="checkbox" checked={value === true} aria-describedby={helpId} onChange={(e) => onChange(e.target.checked)} /> {field.label}
        </label>
        {helpLine}
      </div>
    );
  }
  const v = typeof value === "string" ? value : "";
  const shared = { id, "aria-describedby": helpId, "aria-invalid": invalid || undefined };
  return (
    <div className={`field ${invalid ? "start-open" : ""}`}>
      <label className="field-name" htmlFor={id}>
        {field.label}
        {field.required === false && field.kind !== "choice" && <span className="start-optional">(optional)</span>}
      </label>
      {helpLine}
      {field.kind === "choice" ? (
        <select {...shared} value={v} onChange={(e) => onChange(e.target.value)}>
          {!(field.choices ?? []).includes(v) && <option value={v}>{v || "Choose one"}</option>}
          {(field.choices ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      ) : field.kind === "text" || field.kind === "number" ? (
        <input
          {...shared}
          value={v}
          inputMode={field.kind === "number" ? "decimal" : undefined}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : field.kind === "long" ? (
        <LongText id={id} value={v} onChange={onChange} onKeyDown={onKeyDown} describedBy={helpId} invalid={invalid} onEach={onEach} />
      ) : (
        <textarea
          {...shared}
          className={field.kind === "json" ? "mono" : undefined}
          rows={Math.min(8, Math.max(3, v.split("\n").length))}
          value={v}
          spellCheck={field.kind !== "json"}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
        />
      )}
      {invalid && (
        <span className="issue">
          <Icon name="alert" /> This one is needed.
        </span>
      )}
    </div>
  );
}
