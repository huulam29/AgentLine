// What this computer still needs before a pipeline can run (src/agentline/preflight.py): the
// list of issues, each with a Fix button that opens its steps in place (a form that saves keys
// to the secrets file, the Add an AI tool dialog, a Terminal command, a link), then checks
// again and says "Ready". The editor's small "Needs setup" status opens the same list.
import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { SETTINGS_CHANGED_EVENT } from "../lib/ai";
import { copyText } from "../lib/clipboard";
import { INSTALL_COMMANDS } from "../lib/models";
import { openSetupAndReturn } from "../lib/setup";
import { canSave, editorFixText, fieldProblems, saveAfterTest, fixButtonLabel, recheckSummary, settingsHref, valuesToSave } from "../lib/setupFix";
import type { HarnessPreset, PreflightIssue, PreflightStatus, SetupAction, SetupField } from "../types";
import { AddHarnessDialog } from "./AddHarness";
import { Status } from "./Icon";

export function needsSetup(setup: PreflightStatus | null | undefined): setup is PreflightStatus {
  return !!setup && setup.status === "needs_setup" && setup.issues.length > 0;
}

/** "Fix: ..." without a doubled prefix. */
export function fixText(issue: PreflightIssue): string {
  return issue.fix.replace(/^fix:\s*/i, "");
}

const errText = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e));

type Recheck = () => Promise<PreflightStatus | null>;

export interface FixContext {
  /** check again after a fix; the list shows the new status */
  recheck: Recheck;
  /** the editor: select the step; elsewhere the fix links to the editor */
  onPickNode?: (node: string) => void;
  /** the pipeline file in the editor (`#/pipelines/<file>`), for "Open in the editor" */
  pipelineFile?: string;
}

export function PreflightIssues({
  setup,
  pipeline,
  recheck,
  onPickNode,
  pipelineFile,
}: { setup: PreflightStatus; pipeline?: string } & Partial<FixContext>) {
  const [current, setCurrent] = useState<PreflightStatus>(setup);
  const [note, setNote] = useState<string | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => setCurrent(setup), [setup]);
  const check: Recheck = async () => {
    const next = recheck ? await recheck().catch(() => null) : null;
    if (next) setCurrent(next);
    setNote(recheckSummary(next));
    if (next && !needsSetup(next)) setOpen(null);
    return next;
  };
  if (!needsSetup(current)) {
    return (
      <div className="preflight" role="status">
        <Status s="done">Ready</Status>
        <p className="preflight-lead">{note ?? "This pipeline can run on this computer."}</p>
      </div>
    );
  }
  const n = current.issues.length;
  return (
    <div className="preflight" role="status">
      <p className="preflight-lead">
        {pipeline ? `${pipeline} can't start yet` : "This pipeline can't start yet"}: {n} thing
        {n === 1 ? "" : "s"} to set up on this computer first. The pipeline itself is fine.
      </p>
      {note && <p className="small">{note}</p>}
      <ul className="preflight-list">
        {current.issues.map((i, k) => (
          <li key={`${i.node ?? ""}:${i.kind}:${k}`} className="preflight-item">
            <span className="preflight-msg">{i.message}</span>
            <span className="preflight-fix">{fixText(i)}</span>
            {open === k ? (
              <FixPanel
                action={i.action ?? null}
                ctx={{ recheck: check, onPickNode, pipelineFile }}
                onClose={() => setOpen(null)}
              />
            ) : (
              <div className="row">
                <button type="button" onClick={() => setOpen(k)} aria-expanded={false}>
                  {fixButtonLabel(i.action)}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One issue's steps, in place. */
export function FixPanel({ action, ctx, onClose }: { action: SetupAction | null; ctx: FixContext; onClose: () => void }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const again = async () => {
    setBusy(true);
    setMsg(null);
    const next = await ctx.recheck();
    setBusy(false);
    if (next && needsSetup(next)) setMsg("Not set up yet. Do the step above, then check again.");
  };
  const checkAgain = (
    <button type="button" onClick={() => void again()} disabled={busy}>
      {busy ? "Checking…" : "Check again"}
    </button>
  );
  const close = (
    <button type="button" className="link" onClick={onClose}>
      Close
    </button>
  );
  let body: JSX.Element;
  if (!action) {
    body = (
      <div className="row">
        {checkAgain}
        {close}
      </div>
    );
  } else if (action.kind === "secret") {
    return <SecretForm action={action} recheck={ctx.recheck} onClose={onClose} />;
  } else if (action.kind === "connect") {
    return <ConnectFix recheck={ctx.recheck} onClose={onClose} />;
  } else if (action.kind === "ai_tool") {
    return <AddToolFix action={action} recheck={ctx.recheck} onClose={onClose} />;
  } else if (action.kind === "sign_in" || action.kind === "install") {
    const cmd = action.kind === "sign_in" ? action.command : INSTALL_COMMANDS[action.harness];
    body = (
      <>
        <p className="small">
          {action.kind === "sign_in"
            ? `Open Terminal, run this command and follow the steps to sign in to ${action.label}:`
            : cmd
              ? `Open Terminal and run this command to install ${action.label}:`
              : `Install ${action.label} on this computer.`}
        </p>
        {cmd && <CommandLine command={cmd} />}
        <div className="row">
          {checkAgain}
          {close}
        </div>
      </>
    );
  } else if (action.kind === "settings") {
    body = (
      <div className="row">
        <a className="button-link" href={settingsHref(action.tab)}>
          {action.label}
        </a>
        {checkAgain}
        {close}
      </div>
    );
  } else if (action.kind === "editor") {
    const node = action.node;
    body = (
      <>
        <p className="small">{editorFixText(action)}</p>
        <div className="row">
          {ctx.onPickNode && node ? (
            <button type="button" onClick={() => ctx.onPickNode?.(node)}>
              Show the step
            </button>
          ) : ctx.pipelineFile ? (
            <a className="button-link" href={`#/pipelines/${ctx.pipelineFile}`}>
              Open in the editor
            </a>
          ) : null}
          {checkAgain}
          {close}
        </div>
      </>
    );
  } else {
    body = (
      <>
        <p className="small">{action.label}.</p>
        <div className="row">
          {checkAgain}
          {close}
        </div>
      </>
    );
  }
  return (
    <div className="preflight-fixbox">
      {body}
      {msg && <p className="small issue">{msg}</p>}
    </div>
  );
}

function CommandLine({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="row preflight-cmd">
      <code className="mono grow">{command}</code>
      <button
        type="button"
        onClick={() =>
          void copyText(command).then((ok) => {
            setCopied(ok);
            if (ok) window.setTimeout(() => setCopied(false), 1500);
          })
        }
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

/** The setup popup, on top of whatever is open; checks again when a provider works. */
function ConnectFix({ recheck, onClose }: { recheck: Recheck; onClose: () => void }) {
  const latest = useRef({ recheck, onClose });
  latest.current = { recheck, onClose };
  useEffect(() => {
    const on = () => {
      latest.current.onClose();
      void latest.current.recheck();
    };
    window.addEventListener(SETTINGS_CHANGED_EVENT, on);
    openSetupAndReturn();
    return () => window.removeEventListener(SETTINGS_CHANGED_EVENT, on);
  }, []);
  return (
    <div className="row">
      <button type="button" onClick={openSetupAndReturn}>
        Connect an AI provider
      </button>
    </div>
  );
}

/** Keys and connection values: saved to the secrets file only (PUT /api/secrets/{name}). */
function SecretForm({ action, recheck, onClose }: { action: Extract<SetupAction, { kind: "secret" }>; recheck: Recheck; onClose: () => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<"save" | "test" | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [tested, setTested] = useState<"ok" | "failed" | null>(null);
  const after = saveAfterTest(tested);
  const problems = fieldProblems(action.fields, values);
  const ready = canSave(action.fields, values);
  const save = async () => {
    setBusy("save");
    setMsg(null);
    try {
      for (const [name, value] of Object.entries(valuesToSave(action.fields, values))) await api.putSecret(name, value);
      window.dispatchEvent(new Event(SETTINGS_CHANGED_EVENT));
      setValues({});
      const next = await recheck();
      if (next && needsSetup(next)) setMsg({ ok: true, text: "Saved." });
    } catch (e) {
      setMsg({ ok: false, text: `Couldn't save: ${errText(e)}` });
    } finally {
      setBusy(null);
    }
  };
  const test = async () => {
    if (!action.test) return;
    setBusy("test");
    setMsg(null);
    try {
      const r = await api.connectionTest(action.test, valuesToSave(action.fields, values));
      setTested(r.ok ? "ok" : "failed");
      setMsg(r.ok ? { ok: true, text: r.message ?? "It works." } : { ok: false, text: r.error ?? "It didn't work." });
    } catch (e) {
      setTested("failed");
      setMsg({ ok: false, text: errText(e) });
    } finally {
      setBusy(null);
    }
  };
  return (
    // not a <form>: this shows inside Start a run and Run a list, which are forms. A form in a
    // form makes the browser reload the page, and the key is gone.
    <div
      className="preflight-fixbox"
      role="group"
      aria-label={action.title}
      onKeyDown={(e) => {
        if (e.key !== "Enter" || !(e.target instanceof HTMLInputElement)) return;
        e.preventDefault(); // Enter must not start the run behind it either
        if (ready && busy === null) void save();
      }}
    >
      <strong>{action.title}</strong>
      {action.fields.map((f) => (
        <FieldInput
          key={f.name}
          field={f}
          value={values[f.name] ?? ""}
          problem={problems[f.name]}
          onChange={(v) => {
            setValues((o) => ({ ...o, [f.name]: v }));
            setTested(null);
          }}
        />
      ))}
      <p className="small muted">Saved on this computer in the secrets file, never in the pipeline or the settings file.</p>
      <div className="row">
        <button type="button" className="primary" onClick={() => void save()} disabled={!ready || busy !== null}>
          {busy === "save" ? "Saving…" : after.label}
        </button>
        {action.test && (
          <button type="button" onClick={() => void test()} disabled={busy !== null || Object.keys(problems).length > 0}>
            {busy === "test" ? "Testing…" : "Test connection"}
          </button>
        )}
        <button type="button" className="link" onClick={onClose}>
          Cancel
        </button>
      </div>
      <p className={`small preflight-msg-line ${msg && !msg.ok ? "issue" : ""}`} role={msg && !msg.ok ? "alert" : "status"}>
        {msg?.text}
        {after.warning && (
          <>
            {msg?.text && <br />}
            <strong>{after.warning}</strong>
          </>
        )}
      </p>
    </div>
  );
}

function FieldInput({ field, value, problem, onChange }: { field: SetupField; value: string; problem?: string; onChange: (v: string) => void }) {
  const id = `fix-${field.name}`;
  return (
    <div className="field">
      <label className="field-name" htmlFor={id}>
        {field.label}
      </label>
      <input
        id={id}
        type={field.secret ? "password" : field.name.endsWith("EMAIL") ? "email" : "text"}
        autoComplete="off"
        spellCheck={false}
        value={value}
        placeholder={field.placeholder}
        aria-invalid={problem ? true : undefined}
        aria-describedby={`${id}-help`}
        onChange={(e) => onChange(e.target.value)}
      />
      <span className="help" id={`${id}-help`}>
        {problem ? <span className="issue">{problem}</span> : field.help}
        {!problem && field.link && (
          <>
            {" "}
            <a href={field.link} target="_blank" rel="noreferrer">
              Get one
            </a>
          </>
        )}{" "}
        <span className="mono muted">{field.name}</span>
      </span>
    </div>
  );
}

/** The Add an AI tool dialog on the preset the pipeline names. */
function AddToolFix({ action, recheck, onClose }: { action: Extract<SetupAction, { kind: "ai_tool" }>; recheck: Recheck; onClose: () => void }) {
  const [presets, setPresets] = useState<HarnessPreset[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api
      .settings()
      .then((s) => setPresets(s.presets ?? []))
      .catch((e: unknown) => setErr(errText(e)));
  }, []);
  if (err) {
    return (
      <div className="preflight-fixbox">
        <p className="small issue">Couldn't load the AI tools: {err}</p>
      </div>
    );
  }
  if (!presets) return <p className="small muted">Loading…</p>;
  return (
    <AddHarnessDialog
      presets={presets}
      initial={action.harness}
      onAdded={() => {
        void recheck();
        onClose();
      }}
      onCancel={onClose}
    />
  );
}

/** The editor header's status: nothing when ready, "Needs setup" that opens the list. */
export function SetupBadge({
  setup,
  name,
  onPickNode,
}: {
  setup: PreflightStatus | null | undefined;
  /** the pipeline file, to check again after a fix */
  name?: string;
  onPickNode?: (node: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [fixed, setFixed] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (needsSetup(setup)) setFixed(false);
  }, [setup]);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      const t = e.target as HTMLElement;
      if (t.closest?.(".modal-backdrop")) return; // the Add an AI tool dialog opened from here
      if (box.current && !box.current.contains(t)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector(".modal-backdrop")) setOpen(false);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  if (!needsSetup(setup) && !open) return null;
  const recheck: Recheck = async () => {
    if (!name) return null;
    const r = await api.preflight(name);
    const next: PreflightStatus = { status: r.status === "needs_setup" ? "needs_setup" : "ready", issues: r.issues };
    if (!needsSetup(next)) setFixed(true);
    return next;
  };
  return (
    <span className="preflight-badge" ref={box}>
      <button
        type="button"
        className="link"
        aria-expanded={open}
        title="What this computer still needs before the pipeline can run"
        onClick={() => setOpen((o) => !o)}
      >
        {fixed ? <Status s="done">Ready</Status> : <Status s="needs-review">Needs setup</Status>}
      </button>
      {open && setup && (
        <div className="preflight-pop">
          <PreflightIssues setup={setup} recheck={name ? recheck : undefined} onPickNode={onPickNode} />
        </div>
      )}
    </span>
  );
}
