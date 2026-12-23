// "Compare with…": the run worth comparing with first, then the other runs of the same pipeline,
// and a search over all runs (phase 90).
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import { openCompare } from "../lib/compare";
import { runTitle, runSubtitle, searchParams } from "../lib/runList";
import { formatTime } from "../lib/runs";
import type { RunRow } from "../types";
import "../styles/compare.css";

const SHOWN = 20;
const WHY = { "tried-again": "The try before this one", previous: "The run before this one" };

export function CompareDialog({ run, onClose }: { run: { id: string; flow: string; title?: string | null; number?: number | null }; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<RunRow[] | null>(null);
  const [first, setFirst] = useState<(RunRow & { why: keyof typeof WHY }) | null>(null);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    search.current?.focus();
    return () => opener?.focus?.();
  }, []);
  useEffect(() => {
    let live = true;
    api
      .compareWith(run.id)
      .then((r) => live && setFirst(r.suggested))
      .catch(() => {}); // the list below still works
    return () => {
      live = false;
    };
  }, [run.id]);
  useEffect(() => {
    let live = true;
    const t = setTimeout(
      () => {
        api
          .searchRuns(searchParams({ q, show: "", pipeline: q.trim() ? "" : run.flow }, SHOWN))
          .then((p) => {
            if (!live) return;
            const all = [...p.pinned, ...p.runs];
            setRows(all.filter((r, i) => r.id !== run.id && all.findIndex((x) => x.id === r.id) === i));
            setError(null);
          })
          .catch((e: Error) => live && setError(e.message));
      },
      q ? 200 : 0,
    );
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [q, run.id, run.flow]);
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
    }
    if (e.key !== "Tab" || !box.current) return;
    const all = [...box.current.querySelectorAll<HTMLElement>("button, input")];
    const [start, end] = [all[0], all[all.length - 1]];
    if (document.activeElement === (e.shiftKey ? start : end)) {
      e.preventDefault();
      (e.shiftKey ? end : start)?.focus();
    }
  };
  const pick = (id: string) => {
    onClose();
    openCompare(run.id, id);
  };
  const lead = !q.trim() && first;
  const list = (rows ?? []).filter((r) => !lead || r.id !== first.id);
  const choice = (r: RunRow, note?: string) => (
    <li key={r.id}>
      <button type="button" onClick={() => pick(r.id)}>
        <strong>{runTitle(r)}</strong>
        <span className="small muted">{[note, runSubtitle(r, formatTime(r.created_at))].filter(Boolean).join(" · ")}</span>
      </button>
    </li>
  );
  return createPortal(
    <div className="modal-backdrop" onKeyDown={keys}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="compare-title" ref={box}>
        <h2 id="compare-title">Compare with another run</h2>
        <p className="muted">{runTitle({ ...run, title: run.title ?? "", number: run.number ?? 0 } as RunRow)}</p>
        <label className="field">
          <span className="field-name">Find a run</span>
          <input ref={search} type="search" value={q} placeholder="A word from its name, input or result" onChange={(e) => setQ(e.target.value)} />
        </label>
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        <ul className="compare-choices">
          {lead && choice(first, WHY[first.why])}
          {list.map((r) => choice(r))}
        </ul>
        {rows && !list.length && !lead && (
          <p className="muted">{q.trim() ? "No run matches that." : "This pipeline has no other run yet. Search to compare with a run of another one."}</p>
        )}
        <div className="modal-foot">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
