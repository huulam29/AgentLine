// Where a schedule shows outside the Scheduled page: the pipeline card's line and the editor's
// "Starts" row. Both open the "Run on a schedule" dialog.
import { useCallback, useEffect, useState } from "react";
import { triggerText } from "../lib/fieldWords";
import { SCHEDULES_CHANGED_EVENT, cardLine, schedulesApi, sentenceOf, type ScheduledRow } from "../lib/schedules";
import { watchLine, watchesApi, type WatchRow } from "../lib/watches";
import { FolderDialog } from "./FolderDialog";
import { Icon } from "./Icon";
import { ScheduleDialog } from "./ScheduleDialog";
import "../styles/schedules.css";

const REFRESH_MS = 60_000; // "Next: today" goes stale slowly

/** Every pipeline that starts by itself, by schedule or folder: two requests for all of them. */
export function useSchedules(): {
  rows: ScheduledRow[];
  watches: WatchRow[];
  loaded: boolean;
  error: string | null;
  reload: () => void;
} {
  const [rows, setRows] = useState<ScheduledRow[]>([]);
  const [watches, setWatches] = useState<WatchRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(() => {
    Promise.all([schedulesApi.list(), watchesApi.list()])
      .then(([s, w]) => {
        setRows(s.schedules);
        setWatches(w.watches);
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
  return { rows, watches, loaded, error, reload };
}

export function ScheduleLine({ name, row, watch, loaded }: { name: string; row?: ScheduledRow; watch?: WatchRow; loaded: boolean }) {
  const [open, setOpen] = useState(false);
  if (!loaded) return <div className="schedule-line small">&nbsp;</div>; // keeps the card's height
  return (
    <div className="schedule-line small">
      <button type="button" className="link" title={watch ? watch.folder : row ? sentenceOf(row) : undefined} onClick={() => setOpen(true)}>
        <Icon name={watch ? "folder" : "wait"} />
        {watch ? watchLine(watch) : cardLine(row)}
      </button>
      {open && (watch ? <FolderDialog name={name} onClose={() => setOpen(false)} /> : <ScheduleDialog name={name} onClose={() => setOpen(false)} />)}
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
  const [open, setOpen] = useState<"schedule" | "folder" | null>(null);
  const [sentence, setSentence] = useState<string | null>(null);
  const scheduled = trigger?.type === "schedule";
  const watched = trigger?.type === "folder";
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
      <span>{(scheduled || watched) && trigger.enabled === false ? `Paused. ${text}` : text}</span>{" "}
      {!watched && (
        <button type="button" className="link" disabled={unsaved} onClick={() => setOpen("schedule")}>
          {scheduled ? "Change the schedule" : "Run on a schedule"}
        </button>
      )}
      {!watched && !scheduled && " or "}
      {!scheduled && (
        <button type="button" className="link" disabled={unsaved} onClick={() => setOpen("folder")}>
          {watched ? "Change the folder" : "start on new files"}
        </button>
      )}
      {unsaved && <span className="help"> Save your changes first.</span>}
      {open === "schedule" && <ScheduleDialog name={name} onClose={() => setOpen(null)} onSaved={onSaved} />}
      {open === "folder" && <FolderDialog name={name} onClose={() => setOpen(null)} onSaved={onSaved} />}
    </>
  );
}
