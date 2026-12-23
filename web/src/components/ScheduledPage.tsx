// The Scheduled page (#/scheduled): what runs by itself and when, soonest first; paused ones last.
import { useEffect, useState } from "react";
import { pipelineTitle } from "../lib/approvals";
import { onRunsChanged, toast } from "../lib/live";
import { blockedText, capitalize, schedulesApi, schedulesChanged, sentenceOf, whenText, type ScheduledRow } from "../lib/schedules";
import { formatTime, shownStatusOf } from "../lib/runs";
import { Icon, Status } from "./Icon";
import { ScheduleDialog } from "./ScheduleDialog";
import { useSchedules } from "./ScheduleLine";
import "../styles/schedules.css";

export function ScheduledPage() {
  const { rows, loaded, error, reload } = useSchedules();
  const [dialog, setDialog] = useState<{ name?: string } | null>(null);
  useEffect(() => onRunsChanged(reload), [reload]);
  // #/scheduled?new (the command palette's Run on a Schedule…) opens the dialog
  useEffect(() => {
    const on = () => {
      if (!/^#\/scheduled\?new\b/.test(window.location.hash)) return;
      setDialog({});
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
        {rows.length > 0 && (
          <button type="button" className="primary" onClick={() => setDialog({})}>
            <Icon name="plus" />
            Schedule a pipeline
          </button>
        )}
      </div>
      <div className="page-body home">
        {error && <p className="issue">{error}</p>}
        {!loaded && !error && <p className="muted">Loading…</p>}
        {loaded && !rows.length && (
          <div className="empty-state">
            <h2>Nothing runs on a schedule yet</h2>
            <p className="muted">
              A pipeline can start by itself, for example every weekday at 8 in the morning, with the same input each
              time. It starts only while Agentline is open on this computer.
            </p>
            <button type="button" className="primary" onClick={() => setDialog({})}>
              Schedule a pipeline
            </button>
          </div>
        )}
        {rows.length > 0 && (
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
        {paused.length > 0 && (
          <section aria-labelledby="schedule-paused">
            <h2 id="schedule-paused" className="schedule-head">
              Paused
            </h2>
            {list(paused)}
          </section>
        )}
      </div>
      {dialog && <ScheduleDialog name={dialog.name} onClose={() => setDialog(null)} />}
    </div>
  );
}

function Row({ row: r, onEdit }: { row: ScheduledRow; onEdit: () => void }) {
  const [busy, setBusy] = useState(false);
  const title = pipelineTitle(r.pipeline);
  const blocked = blockedText(r);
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
              <span className="muted">Last scheduled run:</span> <Status s={shownStatusOf(r.last_run)} />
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
