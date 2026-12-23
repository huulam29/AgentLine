// Start a run: pick a pipeline, give its input (JSON from a template, text, or a first chat
// message: the pipeline's start point, src/agentline/pipeline/start.py), go.
import { runsChanged } from "../lib/live";
import { useEffect, useState } from "react";
import { ApiError, api } from "../api";
import { initialText, startBody } from "../lib/start";
import {
  emptyLabels,
  formFields,
  parsePayloadText,
  payloadFrom,
  valuesFrom,
  type FormField,
  type FormValues,
} from "../lib/startForm";
import type { StartInfo, StartInput } from "../types";
import { PreflightIssues, needsSetup } from "./Preflight";

const START_PIPELINE_KEY = "agentline.startPipeline";

/** The pipeline the next Start run dialog opens with (a pipeline card's Run button). */
export function rememberStartPipeline(name: string): void {
  sessionStorage.setItem(START_PIPELINE_KEY, name);
}

function takeStartPipeline(): string {
  const name = sessionStorage.getItem(START_PIPELINE_KEY) ?? "";
  sessionStorage.removeItem(START_PIPELINE_KEY);
  return name;
}

export function StartRunButton({ onStarted }: { onStarted: (runId: string) => void }) {
  const [open, setOpen] = useState(false);
  // #/runs/new (the Mac app's File > Start Run…) opens the dialog
  useEffect(() => {
    const on = () => {
      if (window.location.hash !== "#/runs/new") return;
      setOpen(true);
      window.location.replace("#/runs");
    };
    on();
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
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
  text: "Paste or type the text this pipeline works on.",
  chat: "Say what you need. The gatekeeper asks follow-ups here before the pipeline starts, then stays in the run's Conversation.",
};

export function StartRunDialog({ onClose, onStarted }: { onClose: () => void; onStarted: (id: string) => void }) {
  const [pipelines, setPipelines] = useState<string[]>([]);
  const [pipeline, setPipeline] = useState("");
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [text, setText] = useState(""); // text / chat input, or the JSON in "Edit as JSON"
  const [fields, setFields] = useState<FormField[]>([]);
  const [values, setValues] = useState<FormValues>({});
  const [base, setBase] = useState<Record<string, unknown>>({});
  const [asJson, setAsJson] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api
      .status()
      .then((s) => {
        setPipelines(s.pipelines);
        const wanted = takeStartPipeline();
        setPipeline((p) => p || (s.pipelines.includes(wanted) ? wanted : "") || s.pipelines[0] || "");
      })
      .catch((e) => setError(String((e as Error).message)));
  }, []);
  useEffect(() => {
    if (!pipeline) return;
    let live = true;
    setInfo(null);
    setError(null);
    const use = (i: StartInfo) => {
      if (!live) return;
      const f = formFields(i.template, i.fields);
      const start = i.template ?? {};
      setInfo(i);
      setFields(f);
      setValues(valuesFrom(f, start));
      setBase(start);
      setAsJson(false);
      setText(initialText(i));
    };
    api
      .startInfo(pipeline)
      .then(use)
      .catch(() => use({ node: null, input: "json", template: {}, fields: [] }));
    return () => {
      live = false;
    };
  }, [pipeline]);
  const input: StartInput = info?.input ?? "json";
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
    if (input !== "json") return startBody(input, text);
    return asJson ? parsePayloadText(text) : payloadFrom(fields, values, base);
  };
  const empty = input === "json" && !asJson ? emptyLabels(fields, values) : [];
  const submitOnCmdEnter = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      e.currentTarget.form?.requestSubmit();
    }
  };
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="start-title">
      <form
        className="modal start-run"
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
            {pipelines.map((p) => (
              <option key={p} value={p}>
                {p}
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
            pipeline={pipeline}
            recheck={async () => {
              const i = await api.startInfo(pipeline);
              if (!needsSetup(i.setup)) setInfo(i); // ready: the input form takes its place
              return i.setup ?? null;
            }}
          />
        )}
        {info && !setup && input !== "json" && (
          <label className="field">
            <span className="field-name" id="start-input-name">
              {input === "chat" ? "Message" : "Input"}
            </span>
            <textarea
              rows={input === "text" ? 10 : 5}
              value={text}
              aria-labelledby="start-input-name"
              aria-describedby={error ? "start-input-help start-error" : "start-input-help"}
              aria-invalid={error ? true : undefined}
              placeholder={input === "chat" ? "What do you need?" : "Type or paste what this pipeline should work on."}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={submitOnCmdEnter}
            />
            <span className="help" id="start-input-help">
              {INPUT_HELP[input]}
            </span>
          </label>
        )}
        {info && !setup && input === "json" && (
          <div className="start-fields">
            <div className="row">
              <span className="help grow">{asJson ? "The run's input as JSON." : fields.length ? INPUT_HELP.json : "This pipeline doesn't ask for any input."}</span>
              <button type="button" className="link" onClick={toggleJson} aria-pressed={asJson}>
                {asJson ? "Back to the form" : "Edit as JSON"}
              </button>
            </div>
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
              fields.map((f) => (
                <FieldInput
                  key={f.key}
                  field={f}
                  value={values[f.key]}
                  onChange={(v) => setValues((vs) => ({ ...vs, [f.key]: v }))}
                  onKeyDown={submitOnCmdEnter}
                />
              ))
            )}
            {empty.length > 0 && <span className="help">Still empty: {empty.join(", ")}</span>}
          </div>
        )}
        {error && (
          <p className="issue" role="alert" id="start-error">
            {error}
          </p>
        )}
        <div className="modal-foot row">
          <button type="button" onClick={onClose}>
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

const KIND_HELP: Partial<Record<FormField["kind"], string>> = {
  list: "One item per line.",
  json: "Advanced: a JSON value.",
};

export function FieldInput({
  field,
  value,
  onChange,
  onKeyDown,
}: {
  field: FormField;
  value: string | boolean | undefined;
  onChange: (v: string | boolean) => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
}) {
  if (field.kind === "boolean") {
    return (
      <label className="field check">
        <input type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} /> {field.label}
      </label>
    );
  }
  const v = typeof value === "string" ? value : "";
  const help = KIND_HELP[field.kind];
  return (
    <label className="field">
      <span className="field-name">{field.label}</span>
      {field.kind === "text" || field.kind === "number" ? (
        <input
          value={v}
          inputMode={field.kind === "number" ? "decimal" : undefined}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <textarea
          className={field.kind === "json" ? "mono" : undefined}
          rows={field.kind === "long" ? 6 : 3}
          value={v}
          spellCheck={field.kind !== "json"}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
        />
      )}
      {help && <span className="help">{help}</span>}
    </label>
  );
}
