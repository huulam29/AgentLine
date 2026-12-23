// "Run on a schedule" (spec 014): when a pipeline starts by itself, in plain words, and what
// those runs work on (the same fields as Start a run). Opened from a pipeline card, the editor,
// the Scheduled page and the command palette (without a pipeline: it asks which).
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import { pipelineTitle } from "../lib/approvals";
import { toast } from "../lib/live";
import {
  CATCHUP_LABELS,
  DAYS,
  DEFAULT_CHOICE,
  EVERY_HOURS,
  KIND_LABELS,
  browserZone,
  changeKind,
  nextLines,
  schedulesApi,
  schedulesChanged,
  sentenceOf,
  toCron,
  zoneLabel,
  zoneOptions,
  type Catchup,
  type Choice,
  type ChoiceKind,
  type ScheduleDetail,
  type SchedulePreview,
} from "../lib/schedules";
import { emptyLabels, formFields, payloadFrom, valuesFrom, type FormField, type FormValues } from "../lib/startForm";
import type { PipelineSummary } from "../types";
import { Icon, Status } from "./Icon";
import { FieldInput } from "./StartRun";
import "../styles/schedules.css";

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const FOCUSABLE = "button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea, a[href], summary";

export function ScheduleDialog({
  name: given,
  onClose,
  onSaved,
}: {
  /** the pipeline's file name; none: the dialog asks */
  name?: string;
  onClose: () => void;
  onSaved?: () => void;
}) {
  const [name, setName] = useState(given ?? "");
  const [pipelines, setPipelines] = useState<PipelineSummary[]>([]);
  const [detail, setDetail] = useState<ScheduleDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (given) return;
    api
      .pipelines()
      .then((r) => {
        setPipelines(r.pipelines);
        setName((n) => n || r.pipelines[0]?.name || "");
      })
      .catch((e) => setError(errText(e)));
  }, [given]);
  useEffect(() => {
    if (!name) return;
    let live = true;
    setDetail(null);
    setError(null);
    schedulesApi
      .get(name)
      .then((d) => {
        if (live) setDetail(d);
      })
      .catch((e) => {
        if (live) setError(errText(e));
      });
    return () => {
      live = false;
    };
  }, [name]);
  // Escape closes, Tab stays inside, and focus goes back to what opened it
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    box.current?.focus();
    return () => opener?.focus?.();
  }, []);
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab" || !box.current) return;
    const all = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.offsetParent !== null);
    const edge = e.shiftKey ? all[0] : all[all.length - 1];
    if (document.activeElement === edge || (e.shiftKey && document.activeElement === box.current)) {
      e.preventDefault();
      (e.shiftKey ? all[all.length - 1] : all[0])?.focus();
    }
  };
  const saved = (text: string) => {
    toast(text);
    schedulesChanged();
    onSaved?.();
    onClose();
  };
  return createPortal(
    <div className="modal-backdrop" onKeyDown={keys}>
      <div className="modal schedule-dialog" role="dialog" aria-modal="true" aria-labelledby="schedule-title" ref={box} tabIndex={-1}>
        <h2 id="schedule-title">Run on a schedule</h2>
        {given ? (
          <p className="muted schedule-for">{detail ? pipelineTitle(detail.pipeline) : "Loading…"}</p>
        ) : (
          <label className="field">
            <span className="field-name">Pipeline</span>
            <select value={name} onChange={(e) => setName(e.target.value)}>
              {pipelines.map((p) => (
                <option key={p.name} value={p.name}>
                  {pipelineTitle(p.pipeline ?? p.name)}
                </option>
              ))}
            </select>
          </label>
        )}
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        {detail ? (
          <ScheduleForm key={detail.name} detail={detail} onClose={onClose} onSaved={saved} />
        ) : (
          <div className="modal-foot">
            <button type="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}

function ScheduleForm({
  detail,
  onClose,
  onSaved,
}: {
  detail: ScheduleDetail;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const s = detail.schedule;
  const title = pipelineTitle(detail.pipeline);
  const [choice, setChoice] = useState<Choice | null>(s ? s.choice : DEFAULT_CHOICE);
  // the expression as written stays until a choice changes it
  const [cron, setCron] = useState(() => {
    if (s) return s.cron;
    const c = toCron(DEFAULT_CHOICE);
    return "cron" in c ? c.cron : "";
  });
  const [zone, setZone] = useState(s?.timezone ?? browserZone());
  const [catchup, setCatchup] = useState<Catchup>(s?.catchup ?? "latest");
  const [replace, setReplace] = useState(false);
  const [preview, setPreview] = useState<SchedulePreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [turnOff, setTurnOff] = useState(false);
  const [advanced, setAdvanced] = useState(!!s && !s.choice); // what only Advanced can show

  const input = detail.start?.input ?? "json";
  const [text, setText] = useState(typeof s?.input?.text === "string" ? s.input.text : "");
  const fields = useMemo<FormField[]>(
    () => (detail.start && input === "json" ? formFields(detail.start.template, detail.start.fields) : []),
    [detail, input],
  );
  const [values, setValues] = useState<FormValues>(() =>
    valuesFrom(fields, { ...(detail.start?.template ?? {}), ...(s?.input ?? {}) }),
  );
  const empty = emptyLabels(fields, values);
  const zones = useMemo(() => zoneOptions(browserZone(), zone), [zone]);

  const missing = choice ? toCron(choice) : null;
  const choiceError = missing && "error" in missing ? missing.error : null;
  const pick = (c: Choice) => {
    setChoice(c);
    const r = toCron(c);
    if ("cron" in r) setCron(r.cron);
  };
  useEffect(() => {
    if (choiceError) return;
    let live = true;
    const t = setTimeout(() => {
      schedulesApi
        .preview(cron, zone)
        .then((p) => live && setPreview(p))
        .catch((e) => live && setError(errText(e)));
    }, 150);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [cron, zone, choiceError]);

  const typeCron = (v: string) => {
    setCron(v);
    setChoice(null);
  };
  // a typed expression that equals a simple choice shows as one again
  useEffect(() => {
    if (!choice && preview?.choice && preview.ok) setChoice(preview.choice);
    // only when a new preview arrives: `choice` turning null is the user typing
  }, [preview]);

  const act = async (what: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setError(null);
    try {
      await what();
      onSaved(done);
    } catch (e) {
      setError(errText(e));
      setBusy(false);
    }
  };
  const save = () => {
    if (choiceError) return setError(choiceError);
    if (detail.starts_from && !replace) return setError("Confirm that the schedule replaces how this pipeline starts now.");
    let given: Record<string, unknown> | null;
    if (input === "json") {
      const r = payloadFrom(fields, values, s?.input ?? {});
      if ("error" in r) return setError(r.error);
      given = r.payload;
    } else {
      if (!text.trim()) return setError("Say what the scheduled runs should work on.");
      given = { ...(s?.input ?? {}), text: text.trim() };
    }
    void act(
      () => schedulesApi.set(detail.name, { cron, timezone: zone, catchup, input: given, replace }),
      s && !s.enabled ? `Saved. The schedule of ${title} is still paused.` : `${title} now runs on a schedule.`,
    );
  };

  if (detail.problem)
    return (
      <>
        <p className="issue">{detail.problem}</p>
        <div className="modal-foot">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <a className="button-link" href={`#/pipelines/${detail.name}`} onClick={onClose}>
            Open the pipeline
          </a>
        </div>
      </>
    );

  if (turnOff)
    return (
      <>
        <p>
          <strong>Turn off the schedule of {title}?</strong> Its times and what its runs work on are removed, and it
          starts only when you start it. To stop it for a while, pause it instead.
        </p>
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        <div className="modal-foot">
          <button type="button" autoFocus onClick={() => setTurnOff(false)}>
            Back
          </button>
          {s?.enabled && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void act(() => schedulesApi.pause(detail.name), `Paused the schedule of ${title}.`)}
            >
              Pause instead
            </button>
          )}
          <button
            type="button"
            className="danger"
            disabled={busy}
            onClick={() => void act(() => schedulesApi.clear(detail.name), `${title} starts only when you start it now.`)}
          >
            Turn off
          </button>
        </div>
      </>
    );

  const previewError = choiceError ?? preview?.error ?? null;
  return (
    <form
      className="schedule-form"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      {detail.starts_from && (
        <div className="schedule-replace">
          <p>
            <Status s="needs-review">Starts another way now</Status>
          </p>
          <p>
            This pipeline starts when {detail.starts_from}. It can only start one way: with a schedule, that stops.
          </p>
          <label className="check">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace it with a
            schedule
          </label>
        </div>
      )}
      {s && !s.enabled && (
        <div className="row schedule-paused">
          <Status s="pending">Paused</Status>
          <span className="help grow">Nothing starts until you resume it.</span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void act(() => schedulesApi.resume(detail.name), `Resumed the schedule of ${title}.`)}
          >
            Resume
          </button>
        </div>
      )}
      {detail.setup?.status === "needs_setup" && (
        <p className="help">
          <Status s="needs-review">Needs setup</Status> You can save the schedule, but nothing starts until{" "}
          <a href={`#/pipelines/${detail.name}`} onClick={onClose}>
            this pipeline is set up
          </a>
          .
        </p>
      )}
      <div className="schedule-when">
        <label className="field">
          <span className="field-name">How often</span>
          <select
            value={choice?.kind ?? "custom"}
            onChange={(e) => {
              if (e.target.value !== "custom") pick(changeKind(choice ?? DEFAULT_CHOICE, e.target.value as ChoiceKind));
            }}
          >
            {(Object.keys(KIND_LABELS) as ChoiceKind[]).map((k) => (
              <option key={k} value={k}>
                {KIND_LABELS[k]}
              </option>
            ))}
            {!choice && <option value="custom">Custom timing (under Advanced)</option>}
          </select>
        </label>
        {choice?.kind === "monthly" && (
          <label className="field">
            <span className="field-name">On day</span>
            <select value={choice.day} onChange={(e) => pick({ ...choice, day: Number(e.target.value) })}>
              {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
        )}
        {choice?.kind === "hours" && (
          <label className="field">
            <span className="field-name">Every</span>
            <select value={choice.every} onChange={(e) => pick({ ...choice, every: Number(e.target.value) })}>
              {EVERY_HOURS.map((n) => (
                <option key={n} value={n}>
                  {n === 1 ? "hour" : `${n} hours`}
                </option>
              ))}
            </select>
          </label>
        )}
        {choice && (
          <label className="field">
            <span className="field-name">{choice.kind === "hours" ? "Including the time" : "At"}</span>
            <input type="time" value={choice.time} onChange={(e) => pick({ ...choice, time: e.target.value })} />
          </label>
        )}
      </div>
      {choice?.kind === "weekly" && (
        <div className="schedule-days" role="group" aria-label="Days">
          {DAYS.map((d) => {
            const on = choice.days.includes(d.n);
            return (
              <button
                key={d.n}
                type="button"
                aria-pressed={on}
                aria-label={d.name}
                className={on ? "on" : ""}
                onClick={() => pick({ ...choice, days: on ? choice.days.filter((n) => n !== d.n) : [...choice.days, d.n] })}
              >
                {on && <Icon name="check" />}
                {d.short}
              </button>
            );
          })}
        </div>
      )}
      <div className="schedule-preview" aria-live="polite">
        {previewError ? (
          <p className="issue">{previewError}</p>
        ) : preview ? (
          <>
            <p className="schedule-sentence">{sentenceOf(preview)}</p>
            <p className="help">Next times:</p>
            <ul>
              {nextLines(preview.next, zone).map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
            {preview.notes.map((n) => (
              <p key={n} className="help">
                {n}
              </p>
            ))}
          </>
        ) : (
          <p className="muted">Working out the times…</p>
        )}
      </div>

      <fieldset className="group">
        <legend>What each run works on</legend>
        {input !== "json" ? (
          <label className="field">
            <span className="field-name">{input === "chat" ? "First message" : "Text"}</span>
            <textarea
              rows={4}
              value={text}
              placeholder={input === "chat" ? "What do you need?" : "Type or paste what this pipeline should work on."}
              onChange={(e) => setText(e.target.value)}
            />
            <span className="help">
              {input === "chat"
                ? "Every scheduled run starts with this message. If the pipeline asks something back, the run waits for your answer."
                : "Every scheduled run gets this same text."}
            </span>
          </label>
        ) : fields.length ? (
          <>
            <p className="help">Every scheduled run gets these same answers.</p>
            {fields.map((f) => (
              <FieldInput
                key={f.key}
                field={f}
                value={values[f.key]}
                onChange={(v) => setValues((vs) => ({ ...vs, [f.key]: v }))}
                onKeyDown={() => {}}
              />
            ))}
            {empty.length > 0 && <p className="help">Still empty: {empty.join(", ")}</p>}
          </>
        ) : (
          <p className="help">This pipeline doesn&apos;t ask for anything.</p>
        )}
      </fieldset>

      <details className="advanced" open={advanced} onToggle={(e) => setAdvanced(e.currentTarget.open)}>
        <summary>Advanced</summary>
        <label className="field">
          <span className="field-name">Timezone</span>
          <select value={zone} onChange={(e) => setZone(e.target.value)}>
            {zones.map((z) => (
              <option key={z} value={z}>
                {zoneLabel(z)}
                {z === browserZone() ? " (this computer)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field-name">If Agentline was closed at a planned time</span>
          <select value={catchup} onChange={(e) => setCatchup(e.target.value as Catchup)}>
            {(Object.keys(CATCHUP_LABELS) as Catchup[]).map((k) => (
              <option key={k} value={k}>
                {CATCHUP_LABELS[k]}
              </option>
            ))}
          </select>
          <span className="help">Times that pass while the schedule is paused never run later.</span>
        </label>
        <label className="field">
          <span className="field-name">Custom timing (cron)</span>
          <input
            className="mono"
            value={cron}
            spellCheck={false}
            autoComplete="off"
            aria-invalid={!choiceError && preview?.error ? true : undefined}
            aria-describedby="schedule-cron-help"
            onChange={(e) => typeCron(e.target.value)}
          />
          <span className="help" id="schedule-cron-help">
            Five parts: minute, hour, day of the month, month, day of the week. Leave it alone unless you need a time the
            choices above can&apos;t say.
          </span>
        </label>
      </details>

      <p className="help schedule-open">
        <Icon name="alert" /> Runs start only while Agentline is open on this computer and the computer is awake.
      </p>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
      <div className="modal-foot schedule-foot">
        {s && (
          <>
            <button type="button" disabled={busy} onClick={() => setTurnOff(true)}>
              Turn off…
            </button>
            {s.enabled && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void act(() => schedulesApi.pause(detail.name), `Paused the schedule of ${title}.`)}
              >
                Pause
              </button>
            )}
            <span className="spacer" />
          </>
        )}
        <button type="button" onClick={onClose}>
          Cancel
        </button>
        <button type="submit" className="primary" disabled={busy || !!previewError}>
          {busy ? "Saving…" : "Save schedule"}
        </button>
      </div>
    </form>
  );
}
