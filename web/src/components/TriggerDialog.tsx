// The frame of "Run on a schedule" and "Start on new files": which pipeline, Escape, focus.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import { pipelineTitle } from "../lib/approvals";
import type { PipelineSummary } from "../types";
import "../styles/schedules.css";

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const FOCUSABLE = "button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea, a[href], summary";

export function TriggerDialog<D extends { name: string; pipeline: string }>({
  title,
  name: given,
  load,
  onClose,
  children,
}: {
  title: string;
  /** the pipeline's file name; none: the dialog asks */
  name?: string;
  load: (name: string) => Promise<D>;
  onClose: () => void;
  children: (detail: D) => ReactNode;
}) {
  const [name, setName] = useState(given ?? "");
  const [pipelines, setPipelines] = useState<PipelineSummary[]>([]);
  const [detail, setDetail] = useState<D | null>(null);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (given) return;
    api
      .pipelines()
      .then((r) => {
        setPipelines(r.pipelines);
        setName((n) => n || r.pipelines[0]?.name || "");
      })
      .catch((e) => setError(errText(e)));
  }, [given]);
  useEffect(() => {
    if (!name) return;
    let live = true;
    setDetail(null);
    setError(null);
    load(name)
      .then((d) => {
        if (live) setDetail(d);
      })
      .catch((e) => {
        if (live) setError(errText(e));
      });
    return () => {
      live = false;
    };
    // `load` is one of the API clients' functions: it doesn't change
  }, [name]);
  // Escape closes, Tab stays inside, and focus goes back to what opened it
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    box.current?.focus();
    return () => opener?.focus?.();
  }, []);
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab" || !box.current) return;
    const all = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.offsetParent !== null);
    const edge = e.shiftKey ? all[0] : all[all.length - 1];
    if (document.activeElement === edge || (e.shiftKey && document.activeElement === box.current)) {
      e.preventDefault();
      (e.shiftKey ? all[all.length - 1] : all[0])?.focus();
    }
  };
  return createPortal(
    <div className="modal-backdrop" onKeyDown={keys}>
      <div className="modal schedule-dialog" role="dialog" aria-modal="true" aria-labelledby="schedule-title" ref={box} tabIndex={-1}>
        <h2 id="schedule-title">{title}</h2>
        {given ? (
          <p className="muted schedule-for">{detail ? pipelineTitle(detail.pipeline) : "Loading…"}</p>
        ) : (
          <label className="field">
            <span className="field-name">Pipeline</span>
            <select value={name} onChange={(e) => setName(e.target.value)}>
              {pipelines.map((p) => (
                <option key={p.name} value={p.name}>
                  {pipelineTitle(p.pipeline ?? p.name)}
                </option>
              ))}
            </select>
          </label>
        )}
        {error && (
          <p className="issue" role="alert">
            {error}
          </p>
        )}
        {detail ? (
          children(detail)
        ) : (
          <div className="modal-foot">
            <button type="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
