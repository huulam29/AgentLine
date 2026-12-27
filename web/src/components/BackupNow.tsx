// Settings > General > Backup: the data folder as one .zip (POST /api/app/backup), saved through
// saveBlob (a download in a browser, a Save panel in the Mac app). secrets.env is never in it.
// Restore from backup sits next to it (components/RestoreBackup.tsx).
import { useState } from "react";
import { ApiError, api } from "../api";
import { saveBlob } from "../lib/download";
import { BackupDaily } from "./BackupDaily";
import { RestoreBackup } from "./RestoreBackup";

/** Back up now: what the button and the Chat's `backup` action both do. */
export async function backupNow(): Promise<{ filename: string; notes: string }> {
  const { blob, filename, notes } = await api.backup();
  await saveBlob(blob, filename);
  return { filename, notes };
}

export function BackupNow() {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = async () => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      const { filename, notes } = await backupNow();
      setMsg(`Saved ${filename}.${notes ? ` ${notes}` : ""}`);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="backup" aria-labelledby="backup-title">
      <h3 id="backup-title">Backup</h3>
      <p className="help">
        One .zip of the data folder: runs and history, settings, people, chat links, Chat conversations, artifacts,
        pipelines and lessons. API keys are left out. Restore from backup replaces the data folder with a backup and
        keeps the current data as a safety copy.
      </p>
      <div className="row">
        <button type="button" onClick={() => void run()} disabled={busy}>
          {busy ? "Backing up…" : "Back up now"}
        </button>
        <RestoreBackup />
      </div>
      {msg && (
        <p className="small" role="status">
          {msg}
        </p>
      )}
      {err && <p className="issue small">{err}</p>}
      <BackupDaily />
    </section>
  );
}
