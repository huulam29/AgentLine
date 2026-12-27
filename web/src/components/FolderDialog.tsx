// "Start on new files" (spec 025): the folder whose new files start a pipeline, and what else its
// runs work on. Opened from the Scheduled page, a pipeline card, the editor and the palette.
import { useMemo, useState } from "react";
import { pipelineTitle } from "../lib/approvals";
import { toast } from "../lib/live";
import { schedulesChanged } from "../lib/schedules";
import { emptyLabels, payloadFrom, startForm, unanswered, unansweredError, valuesFrom, type FormField, type FormValues } from "../lib/startForm";
import { folderName, watchesApi, type WatchDetail } from "../lib/watches";
import { FolderPicker } from "./FolderPicker";
import { Icon, Status } from "./Icon";
import { StartForm } from "./StartRun";
import { TriggerDialog } from "./TriggerDialog";

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function FolderDialog({ name, onClose, onSaved }: { name?: string; onClose: () => void; onSaved?: () => void }) {
  const saved = (text: string) => {
    toast(text);
    schedulesChanged();
    onSaved?.();
    onClose();
  };
  return (
    <TriggerDialog title="Start on new files" name={name} load={watchesApi.get} onClose={onClose}>
      {(detail) => <FolderForm key={detail.name} detail={detail} onClose={onClose} onSaved={saved} />}
    </TriggerDialog>
  );
}

function FolderForm({ detail, onClose, onSaved }: { detail: WatchDetail; onClose: () => void; onSaved: (message: string) => void }) {
  const w = detail.watch;
  const title = pipelineTitle(detail.pipeline);
  const [folder, setFolder] = useState(w?.folder ?? "");
  const [picking, setPicking] = useState(false);
  const [into, setInto] = useState(w?.into ?? detail.fields[0] ?? "");
  const [replace, setReplace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState<string[]>([]);
  const all = useMemo<FormField[]>(() => (detail.start ? startForm(detail.start).fields : []), [detail]);
  const fields = all.filter((f) => f.key !== into);
  const [values, setValues] = useState<FormValues>(() => valuesFrom(all, { ...(detail.start?.template ?? {}), ...(w?.input ?? {}) }));
  const empty = emptyLabels(fields, values);
  const label = (key: string) => all.find((f) => f.key === key)?.label ?? key;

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
    if (!folder.trim()) return setError("Choose the folder first.");
    if (detail.starts_from && !replace) return setError("Confirm that the folder replaces how this pipeline starts now.");
    const open = unanswered(fields, values);
    setMissing(open.map((f) => f.key));
    if (open.length) return setError(unansweredError(open));
    const kept = { ...(w?.input ?? {}) };
    delete kept[into];
    const r = payloadFrom(fields, values, kept);
    if ("error" in r) return setError(r.error);
    void act(
      () => watchesApi.set(detail.name, { folder: folder.trim(), into: detail.fields.length > 1 ? into : null, input: r.payload, replace }),
      w && !w.enabled ? `Saved. ${title} is still paused.` : `${title} now starts for each new file in ${folderName(folder)}.`,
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

  return (
    // the picker is a form of its own, so it can't sit inside this one
    <>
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
          <p>This pipeline starts {detail.starts_from}. It can only start one way: with a folder, that stops.</p>
          <label className="check">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace it with a folder
          </label>
        </div>
      )}
      {w && (!w.enabled || w.stopped) && (
        <div className="row schedule-paused">
          <Status s={w.enabled ? "needs-review" : "pending"}>{w.enabled ? "Stopped" : "Paused"}</Status>
          <span className="help grow">
            {w.enabled ? w.stopped : "Nothing starts until you resume it. Files that arrive meanwhile are left alone."}
          </span>
          <button type="button" disabled={busy} onClick={() => void act(() => watchesApi.resume(detail.name), `Resumed ${title}.`)}>
            Resume
          </button>
        </div>
      )}
      {detail.setup?.status === "needs_setup" && (
        <p className="help">
          <Status s="needs-review">Needs setup</Status> You can save the folder, but nothing starts until{" "}
          <a href={`#/pipelines/${detail.name}`} onClick={onClose}>
            this pipeline is set up
          </a>
          .
        </p>
      )}
      <div className="field">
        <label className="field-name" htmlFor="watch-folder">
          Folder
        </label>
        <div className="row">
          <input
            id="watch-folder"
            className="grow"
            value={folder}
            placeholder="~/Documents/Offers"
            spellCheck={false}
            autoComplete="off"
            aria-describedby="watch-folder-help"
            onChange={(e) => setFolder(e.target.value)}
          />
          <button type="button" onClick={() => setPicking(true)}>
            Choose…
          </button>
        </div>
        <span className="help" id="watch-folder-help">
          Each file you put there from now on starts one run. Files already in it are left alone, and Agentline never
          changes or removes a file.
        </span>
      </div>
      {detail.fields.length > 1 && (
        <label className="field">
          <span className="field-name">The file&apos;s text goes into</span>
          <select value={into} onChange={(e) => setInto(e.target.value)}>
            {detail.fields.map((f) => (
              <option key={f} value={f}>
                {label(f)}
              </option>
            ))}
          </select>
        </label>
      )}
      {fields.length > 0 && (
        <fieldset className="group">
          <legend>The other questions</legend>
          <p className="help">Every run gets the same answers.</p>
          <StartForm fields={fields} values={values} onChange={setValues} missing={missing} />
          {empty.length > 0 && <p className="help">Still empty: {empty.join(", ")}</p>}
        </fieldset>
      )}
      <p className="help">
        It reads the same files as Start a run: Word, Excel, PowerPoint, PDF, text, web pages and saved emails. Their text goes to
        your AI provider.
      </p>
      <p className="help schedule-open">
        <Icon name="alert" /> Agentline has to be open. Files that arrive while it is closed start when you open it.
      </p>
      {error && (
        <p className="issue" role="alert">
          {error}
        </p>
      )}
      <div className="modal-foot schedule-foot">
        {w && (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => void act(() => watchesApi.clear(detail.name), `${title} starts only when you start it now.`)}
            >
              Turn off
            </button>
            {w.enabled && (
              <button type="button" disabled={busy} onClick={() => void act(() => watchesApi.pause(detail.name), `Paused ${title}.`)}>
                Pause
              </button>
            )}
            <span className="spacer" />
          </>
        )}
        <button type="button" onClick={onClose}>
          Cancel
        </button>
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </form>
    {picking && (
      <FolderPicker
        start={folder}
        title="Choose the folder to watch"
        onCancel={() => setPicking(false)}
        onChoose={(p) => {
          setPicking(false);
          setFolder(p);
          setError(null);
        }}
      />
    )}
    </>
  );
}
