// Settings > General > Space used (GET /api/app/storage). Looked up when asked: a data folder can
// hold whole checkouts, so it isn't measured on every visit.
import { useState } from "react";
import { ApiError, api, type StorageApi } from "../api";
import { sizeWords } from "../lib/size";
import "../styles/space-used.css";

export function SpaceUsed() {
  const [busy, setBusy] = useState(false);
  const [used, setUsed] = useState<StorageApi | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const look = async () => {
    setBusy(true);
    setErr(null);
    try {
      setUsed(await api.storage());
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="space-used" aria-labelledby="space-used-title">
      <h3 id="space-used-title">Space used</h3>
      <p className="help">How much room your data takes on this computer, and what takes it.</p>
      <div role="status">
        {used && (
          <p>
            {used.complete ? "" : "At least "}
            <strong>{sizeWords(used.total)}</strong>
            {used.free !== null && `, with ${sizeWords(used.free)} free on the disk`}.
          </p>
        )}
      </div>
      {used && (
        <ul className="space-used-list">
          {used.groups.map((g) => (
            <li key={g.key}>
              <span>
                {g.name}
                {g.about && <span className="small help">{g.about}</span>}
              </span>
              <span className="space-used-size">{sizeWords(g.bytes)}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="row">
        <button type="button" onClick={() => void look()} disabled={busy}>
          {busy ? "Looking…" : used ? "Look again" : "Show space used"}
        </button>
      </div>
      {err && <p className="issue small">{err}</p>}
    </section>
  );
}
