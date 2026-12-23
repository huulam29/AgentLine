// Where a schedule shows outside the Scheduled page: the pipeline card's line and the editor's
// "Starts" row. Both open the "Run on a schedule" dialog.
import { useCallback, useEffect, useState } from "react";
import { triggerText } from "../lib/fieldWords";
import { SCHEDULES_CHANGED_EVENT, cardLine, schedulesApi, sentenceOf, type ScheduledRow } from "../lib/schedules";
import { Icon } from "./Icon";
import { ScheduleDialog } from "./ScheduleDialog";
import "../styles/schedules.css";

const REFRESH_MS = 60_000; // "Next: today" goes stale slowly

/** Every scheduled pipeline by file name, for the cards; one request for all of them. */
export function useSchedules(): { rows: ScheduledRow[]; loaded: boolean; error: string | null; reload: () => void } {
  const [rows, setRows] = useState<ScheduledRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    schedulesApi
      .list()
      .then((r) => {
        setRows(r.schedules);
        setLoaded(true);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    reload();
    const t = setInterval(reload, REFRESH_MS);
    window.addEventListener(SCHEDULES_CHANGED_EVENT, reload);
    return () => {
      clearInterval(t);
      window.removeEventListener(SCHEDULES_CHANGED_EVENT, reload);
    };
  }, [reload]);
  return { rows, loaded, error, reload };
}

export function ScheduleLine({ name, row, loaded }: { name: string; row?: ScheduledRow; loaded: boolean }) {
  const [open, setOpen] = useState(false);
  if (!loaded) return <div className="schedule-line small">&nbsp;</div>; // keeps the card's height
  return (
    <div className="schedule-line small">
      <button type="button" className="link" title={row ? sentenceOf(row) : undefined} onClick={() => setOpen(true)}>
        <Icon name="wait" />
        {cardLine(row)}
      </button>
      {open && <ScheduleDialog name={name} onClose={() => setOpen(false)} />}
    </div>
  );
}

export function StartsRow({
  name,
  trigger,
  unsaved,
  onSaved,
}: {
  name: string;
  trigger: Record<string, unknown> | null;
  /** the editor has changes of its own: saving a schedule under them would collide */
  unsaved: boolean;
  onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [sentence, setSentence] = useState<string | null>(null);
  const scheduled = trigger?.type === "schedule";
  const cron = scheduled ? String(trigger.schedule ?? "") : "";
  const zone = scheduled ? String(trigger.timezone ?? "UTC") : "";
  useEffect(() => {
    setSentence(null);
    if (!cron) return;
    let live = true;
    schedulesApi
      .preview(cron, zone)
      .then((p) => live && setSentence(sentenceOf(p)))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [cron, zone]);
  const text = sentence ? `${sentence}.` : triggerText(trigger);
  return (
    <>
      <span>{scheduled && trigger.enabled === false ? `Paused. ${text}` : text}</span>{" "}
      <button type="button" className="link" disabled={unsaved} onClick={() => setOpen(true)}>
        {scheduled ? "Change the schedule" : "Run on a schedule"}
      </button>
      {unsaved && <span className="help"> Save your changes first.</span>}
      {open && <ScheduleDialog name={name} onClose={() => setOpen(false)} onSaved={onSaved} />}
    </>
  );
}
