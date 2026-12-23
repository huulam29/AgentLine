// The Scheduled page (#/scheduled): what runs by itself and when, soonest first; paused ones last.
import { useEffect, useState } from "react";
import { pipelineTitle } from "../lib/approvals";
import { onRunsChanged, toast } from "../lib/live";
import { blockedText, capitalize, failingText, schedulesApi, schedulesChanged, sentenceOf, whenText, type ScheduledRow } from "../lib/schedules";
import { formatTime, shownStatusOf } from "../lib/runs";
import { watchBlocked, watchesApi, type WatchRow } from "../lib/watches";
import { FolderDialog } from "./FolderDialog";
import { Icon, Status } from "./Icon";
import { ScheduleDialog } from "./ScheduleDialog";
import { useSchedules } from "./ScheduleLine";
import "../styles/schedules.css";

export function ScheduledPage() {
  const { rows, watches, loaded, error, reload } = useSchedules();
  const [dialog, setDialog] = useState<{ name?: string; folder?: boolean } | null>(null);
  const any = rows.length + watches.length > 0;
  useEffect(() => onRunsChanged(reload), [reload]);
  // #/scheduled?new and ?folder (the command palette) open the dialogs
  useEffect(() => {
    const on = () => {
      const what = /^#\/scheduled\?(new|folder)\b/.exec(window.location.hash)?.[1];
      if (!what) return;
      setDialog({ folder: what === "folder" });
      window.location.replace("#/scheduled");
    };
    on();
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const active = rows.filter((r) => r.enabled);
  const paused = rows.filter((r) => !r.enabled);
  const list = (items: ScheduledRow[]) => (
    <ul className="schedule-list">
      {items.map((r) => (
        <Row key={r.name} row={r} onEdit={() => setDialog({ name: r.name })} />
      ))}
    </ul>
  );
  return (
    <div className="page">
      <div className="toolbar">
        <strong>Scheduled</strong>
        <span className="spacer" />
        {any && (
          <>
            <button type="button" onClick={() => setDialog({ folder: true })}>
              Watch a folder
            </button>
            <button type="button" className="primary" onClick={() => setDialog({})}>
              <Icon name="plus" />
              Schedule a pipeline
            </button>
          </>
        )}
      </div>
      <div className="page-body home">
        {error && <p className="issue">{error}</p>}
        {!loaded && !error && <p className="muted">Loading…</p>}
        {loaded && !any && (
          <div className="empty-state">
            <h2>Nothing runs by itself yet</h2>
            <p className="muted">
              A pipeline can start by itself, for example every weekday at 8 in the morning, with the same input each
              time, or for every file you put in a folder. It starts only while Agentline is open on this computer.
            </p>
            <div className="row schedule-choices">
              <button type="button" className="primary" onClick={() => setDialog({})}>
                Schedule a pipeline
              </button>
              <button type="button" onClick={() => setDialog({ folder: true })}>
                Watch a folder
              </button>
            </div>
          </div>
        )}
        {any && (
          <p className="help schedule-open">
            <Icon name="alert" /> Runs start only while Agentline is open on this computer and the computer is awake.
          </p>
        )}
        {active.length > 0 && (
          <section aria-labelledby="schedule-next">
            <h2 id="schedule-next" className="schedule-head">
              Coming up
            </h2>
            {list(active)}
          </section>
        )}
        {watches.length > 0 && (
          <section aria-labelledby="schedule-files">
            <h2 id="schedule-files" className="schedule-head">
              When a file arrives
            </h2>
            <ul className="schedule-list">
              {watches.map((w) => (
                <FolderRow key={w.name} row={w} onEdit={() => setDialog({ name: w.name, folder: true })} />
              ))}
            </ul>
          </section>
        )}
        {paused.length > 0 && (
          <section aria-labelledby="schedule-paused">
            <h2 id="schedule-paused" className="schedule-head">
              Paused
            </h2>
            {list(paused)}
          </section>
        )}
      </div>
      {dialog && !dialog.folder && <ScheduleDialog name={dialog.name} onClose={() => setDialog(null)} />}
      {dialog?.folder && <FolderDialog name={dialog.name} onClose={() => setDialog(null)} />}
    </div>
  );
}

function Row({ row: r, onEdit }: { row: ScheduledRow; onEdit: () => void }) {
  const [busy, setBusy] = useState(false);
  const title = pipelineTitle(r.pipeline);
  const blocked = blockedText(r);
  const failing = failingText(r);
  const toggle = async () => {
    setBusy(true);
    try {
      await (r.enabled ? schedulesApi.pause : schedulesApi.resume)(r.name);
      toast(`${r.enabled ? "Paused" : "Resumed"} the schedule of ${title}.`);
      schedulesChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="card schedule-row">
      <div className="schedule-main">
        <a className="home-card-title" href={`#/pipelines/${r.name}`}>
          {title}
        </a>
        <span>{r.error ?? sentenceOf(r)}</span>
        <span className="schedule-facts small">
          {blocked && (
            <a href={`#/pipelines/${r.name}`} title="Open it to see what to do">
              <Status s="needs-review">{blocked}</Status>
            </a>
          )}
          {r.last_run ? (
            <a className="home-last-run" href={`#/runs/${r.last_run.id}`} title={formatTime(r.last_run.created_at)}>
              {failing ? (
                <Status s="dead">{failing}</Status>
              ) : (
                <>
                  <span className="muted">Last scheduled run:</span> <Status s={shownStatusOf(r.last_run)} />
                </>
              )}
            </a>
          ) : (
            <span className="muted">No scheduled run yet</span>
          )}
        </span>
      </div>
      <div className="schedule-next">
        {!r.enabled ? (
          <Status s="pending">Paused</Status>
        ) : r.next.length ? (
          <>
            <span className="muted small">{blocked ? "Would run" : "Next"}</span>
            <strong>{capitalize(whenText(r.next[0]))}</strong>
            {r.next[1] && <span className="muted small">then {whenText(r.next[1])}</span>}
          </>
        ) : null}
      </div>
      <div className="row schedule-actions">
        <button type="button" onClick={onEdit} aria-label={`Change the schedule of ${title}`}>
          Change
        </button>
        <button type="button" disabled={busy} onClick={() => void toggle()} aria-label={`${r.enabled ? "Pause" : "Resume"} the schedule of ${title}`}>
          {r.enabled ? "Pause" : "Resume"}
        </button>
      </div>
    </li>
  );
}

function FolderRow({ row: w, onEdit }: { row: WatchRow; onEdit: () => void }) {
  const [busy, setBusy] = useState(false);
  const title = pipelineTitle(w.pipeline);
  const blocked = watchBlocked(w);
  // resuming also clears what stopped it (failed runs in a row), so both show Resume
  const resume = !w.enabled || !!w.stopped;
  const toggle = async () => {
    setBusy(true);
    try {
      await (resume ? watchesApi.resume : watchesApi.pause)(w.name);
      toast(`${resume ? "Resumed" : "Paused"} ${title}.`);
      schedulesChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="card schedule-row">
      <div className="schedule-main">
        <a className="home-card-title" href={`#/pipelines/${w.name}`}>
          {title}
        </a>
        <span className="schedule-folder">
          Each new file in <strong>{w.folder}</strong>
        </span>
        <span className="schedule-facts small">
          {!w.enabled && <Status s="pending">Paused</Status>}
          {blocked && <Status s="needs-review">{blocked}</Status>}
          {w.last_run ? (
            <a className="home-last-run" href={`#/runs/${w.last_run.id}`} title={formatTime(w.last_run.created_at)}>
              <span className="muted">Last run for a file:</span> <Status s={shownStatusOf(w.last_run)} />
            </a>
          ) : (
            <span className="muted">No file yet</span>
          )}
        </span>
        {w.problems.length > 0 && (
          <details className="small">
            <summary>
              {w.problems.length === 1 ? "1 file couldn't be read" : `${w.problems.length} files couldn't be read`}
            </summary>
            <ul className="schedule-problems">
              {w.problems.map((p) => (
                <li key={p.name}>
                  <strong>{p.name}</strong> {p.why}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
      <div className="row schedule-actions">
        <button type="button" onClick={onEdit} aria-label={`Change the folder of ${title}`}>
          Change
        </button>
        <button type="button" disabled={busy} onClick={() => void toggle()} aria-label={`${resume ? "Resume" : "Pause"} ${title}`}>
          {resume ? "Resume" : "Pause"}
        </button>
      </div>
    </li>
  );
}
