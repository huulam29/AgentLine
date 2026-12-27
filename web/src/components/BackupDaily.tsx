// Settings > General > Backup: a backup every day into a folder (spec 041; agentline/autobackup.py).
import { useEffect, useState } from "react";
import { api, type DailyBackup } from "../api";
import { formatTime } from "../lib/runs";
import { sizeWords } from "../lib/size";
import { FolderPicker } from "./FolderPicker";

/** Backups get a folder of their own in the one that was picked. */
export function backupFolder(picked: string): string {
  const sep = picked.includes("\\") ? "\\" : "/";
  return /agentline|backup/i.test(picked.split(sep).pop() ?? "") ? picked : `${picked.replace(/[\\/]$/, "")}${sep}Agentline backups`;
}

export function BackupDaily() {
  const [b, setB] = useState<DailyBackup | null>(null);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const waiting = !!b?.on && !b.last && !b.error;
  useEffect(() => {
    void api.dailyBackup().then(setB, () => undefined);
  }, []);
  useEffect(() => {
    if (!waiting) return; // the first one is made within a minute
    const t = setInterval(() => void api.dailyBackup().then(setB, () => undefined), 3000);
    return () => clearInterval(t);
  }, [waiting]);
  if (!b) return null;
  const save = async (on: boolean, folder?: string) => {
    setBusy(true);
    setErr(null);
    try {
      setB(await api.setDailyBackup(on, folder));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="backup-daily">
      <h4>Every day</h4>
      {b.on ? (
        <p className="small">
          Agentline backs up once a day while it is open, into <span className="mono">{b.folder}</span>, and keeps the last {b.keep}.{" "}
          {b.last ? `The last one was made ${formatTime(b.last.at)} (${sizeWords(b.last.bytes)}).` : waiting ? "The first one is made in a moment." : ""}
        </p>
      ) : (
        <p className="help">
          Agentline can do this once a day and keep the last {b.keep}. Choose a folder that also lives somewhere else, such as iCloud Drive, Dropbox or a second
          disk: a backup on the same disk is lost when the disk is.
        </p>
      )}
      {b.on && b.error && (
        <p className="issue small" role="alert">
          The last try didn't work. {b.error} Agentline tries again every hour.
        </p>
      )}
      <div className="row">
        {!b.on && b.folder && (
          <button type="button" disabled={busy} onClick={() => void save(true)}>
            Turn on again
          </button>
        )}
        <button type="button" disabled={busy} onClick={() => setPicking(true)}>
          {b.on || b.folder ? "Choose another folder…" : "Back up every day…"}
        </button>
        {b.on && (
          <button type="button" disabled={busy} onClick={() => void save(false)}>
            Turn off
          </button>
        )}
      </div>
      {err && <p className="issue small">{err}</p>}
      {picking && (
        <FolderPicker
          start={b.folder?.replace(/[\\/]Agentline backups$/, "") ?? "~"}
          title="Choose where the backups go"
          onCancel={() => setPicking(false)}
          onChoose={(p) => {
            setPicking(false);
            void save(true, backupFolder(p));
          }}
        />
      )}
    </div>
  );
}
