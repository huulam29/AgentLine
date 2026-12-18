// Restore from a backup (Settings > General, next to Back up now; the Chat's `restore_backup`).
// The engine can't replace its data folder while it runs, so the .zip is checked and staged
// (POST /api/app/restore), the engine restarts and restores it before it opens the data, and
// the page reloads. The outcome is shown once, on the next load, by <RestoreBanner>.
import { useEffect, useRef, useState } from "react";
import { ApiError, api, type RestoreResult, type RestoreSummary } from "../api";
import { engineAnswers, expectRestart } from "../lib/engine";
import { isMacApp, nativeCall } from "../lib/native";

const errText = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e));

/** Wait for the engine to go away and come back, then reload the page (fresh data). */
export async function reloadWhenBack(answers: () => Promise<boolean> = () => engineAnswers(), reload = () => window.location.reload(), stepMs = 1000): Promise<boolean> {
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
  let wentAway = false;
  for (let i = 0; i < 240; i++) {
    const up = await answers();
    if (!up) wentAway = true;
    else if (wentAway || i >= 30) {
      reload();
      return true;
    }
    await sleep(stepMs);
  }
  return false;
}

/** Stage the backup and restart the engine: what the dialog and the Chat both do. */
export async function restoreFromBackup(file: Blob): Promise<{ result: string; restarting: boolean }> {
  const r = await api.restoreBackup(file);
  if (r.restart === "manual") {
    return { result: "The backup is checked and waiting. Restart the engine to restore it.", restarting: false };
  }
  if (r.restart === "app") await nativeCall("engine.restart");
  else expectRestart();
  void reloadWhenBack();
  return { result: "Restoring: the engine is restarting, and this page reloads when it's back.", restarting: true };
}

export function describeBackup(b: RestoreSummary | undefined | null): string {
  if (!b?.created) return "the backup";
  const d = new Date(b.created);
  return `the backup from ${Number.isNaN(d.getTime()) ? b.created : d.toLocaleString()}`;
}

/** "Restore from backup…": choose the .zip, confirm, restore. */
export function RestoreBackup() {
  const [local, setLocal] = useState<boolean | null>(null);
  const [home, setHome] = useState<string>("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const confirmBtn = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    api
      .appInfo()
      .then((i) => {
        setLocal(i.local || isMacApp());
        setHome(i.data_folder);
      })
      .catch(() => setLocal(isMacApp()));
  }, []);
  useEffect(() => {
    if (file) confirmBtn.current?.focus();
  }, [file]);
  const cancel = () => {
    setFile(null);
    if (picker.current) picker.current.value = "";
  };
  const go = async () => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await restoreFromBackup(file);
      setMsg(r.result);
      setFile(null);
    } catch (e) {
      setErr(errText(e));
      setFile(null);
    } finally {
      setBusy(false);
      if (picker.current) picker.current.value = "";
    }
  };
  if (local === false) {
    return <p className="small muted">Restore works only on the computer the engine runs on.</p>;
  }
  return (
    <>
      <button type="button" onClick={() => picker.current?.click()} disabled={busy || local === null}>
        Restore from backup…
      </button>
      <input
        ref={picker}
        type="file"
        accept=".zip,application/zip"
        hidden
        aria-label="backup file to restore"
        onChange={(e) => {
          setMsg(null);
          setErr(null);
          setFile(e.target.files?.[0] ?? null);
        }}
      />
      {msg && (
        <p className="small" role="status">
          {msg}
        </p>
      )}
      {err && (
        <p className="issue small" role="alert">
          {err}
        </p>
      )}
      {file && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="restore-title"
          onKeyDown={(e) => {
            if (e.key === "Escape" && !busy) cancel();
          }}
        >
          <div className="modal">
            <h2 id="restore-title">Restore from this backup?</h2>
            <p>
              <strong className="mono">{file.name}</strong> replaces everything in the data folder: runs and their history, settings, people, chat
              links, Chat conversations, artifacts, and the pipelines and lessons kept there.
            </p>
            <ul className="small">
              <li>
                Your current data isn&apos;t deleted. It&apos;s kept as a safety copy next to the data folder
                {home ? (
                  <>
                    , named <span className="mono">{home.split(/[\\/]/).pop()}.before-restore-</span> and the date
                  </>
                ) : null}
                .
              </li>
              <li>API keys stay as they are, unless the backup has its own.</li>
              <li>The engine restarts. Runs that are going now stop, and stay in the safety copy.</li>
            </ul>
            <div className="row">
              <span className="spacer" />
              <button type="button" onClick={cancel} disabled={busy}>
                Cancel
              </button>
              <button ref={confirmBtn} type="button" className="danger" onClick={() => void go()} disabled={busy}>
                {busy ? "Checking the backup…" : "Restore and restart"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

/** How the last restore went (shown once, after the reload), or a backup still waiting. */
export function RestoreBanner() {
  const [last, setLast] = useState<RestoreResult | null>(null);
  const [pending, setPending] = useState<RestoreSummary | null>(null);
  useEffect(() => {
    api
      .restoreStatus()
      .then((s) => {
        setLast(s.last);
        setPending(s.pending);
      })
      .catch(() => {});
  }, []);
  const dismiss = () => {
    setLast(null);
    void api.restoreSeen().catch(() => {});
  };
  return (
    <>
      {last?.ok && (
        <div className="banner banner-info row" role="status">
          <span className="grow">
            Restored {describeBackup(last.backup)}.{last.notes?.length ? ` ${last.notes.join(" ")}` : ""} Your data from before is
            kept as a safety copy{last.previous ? ": " : "."}
            {last.previous && <span className="mono">{last.previous}</span>}
          </span>
          <button type="button" onClick={dismiss}>
            Dismiss
          </button>
        </div>
      )}
      {last && !last.ok && (
        <div className="banner banner-error row" role="alert">
          <span className="grow">The restore didn&apos;t work, and nothing was changed: {last.error}</span>
          <button type="button" onClick={dismiss}>
            Dismiss
          </button>
        </div>
      )}
      {pending && (
        <div className="banner banner-warn row" role="status">
          <span className="grow">{describeBackup(pending)[0].toUpperCase() + describeBackup(pending).slice(1)} is waiting to be restored. Restart the engine to restore it.</span>
          <button
            type="button"
            onClick={() =>
              void api
                .restoreCancel()
                .then(() => setPending(null))
                .catch(() => {})
            }
          >
            Don&apos;t restore
          </button>
        </div>
      )}
    </>
  );
}
