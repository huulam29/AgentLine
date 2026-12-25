// The versions of one result (spec 038): the runs made from each other by "Ask for changes", so a person can go
// back to an earlier one, and see two side by side. Nothing for a run that stands alone.
import { useEffect, useState } from "react";
import { api } from "../api";
import { openCompare } from "../lib/compare";
import { onRunsChanged } from "../lib/live";
import type { RunVersion } from "../types";

export function RunVersions({ id }: { id: string }) {
  const [list, setList] = useState<RunVersion[]>([]);
  useEffect(() => {
    let live = true;
    const load = () => {
      api
        .runVersions(id)
        .then((r) => live && setList(r.versions))
        .catch(() => {}); // only a way to get around: the page works without it
    };
    load();
    const off = onRunsChanged(load);
    return () => {
      live = false;
      off();
    };
  }, [id]);
  const me = list.find((v) => v.id === id);
  if (!me) return null;
  const from = list.find((v) => v.version === me.of);
  return (
    <nav className="run-versions small" aria-label="Versions of this result">
      <div className="row">
        {list.map((v) => (
          <a
            key={v.id}
            href={`#/runs/${encodeURIComponent(v.id)}`}
            aria-current={v.id === id ? "page" : undefined}
            title={v.asked ? `Asked for: ${v.asked}` : "The first one"}
          >
            Version {v.version}
          </a>
        ))}
        {from && (
          <button type="button" className="link" onClick={() => openCompare(from.id, id)}>
            Compare with version {from.version}
          </button>
        )}
      </div>
      {from && (
        <p className="muted">
          Version {from.version}, with this change: {me.asked}
        </p>
      )}
    </nav>
  );
}
