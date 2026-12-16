// What this computer still needs before a pipeline can run (src/agentline/preflight.py): the
// list of issues with their fixes, and the editor's small "Needs setup" status that opens it.
import { useEffect, useRef, useState } from "react";
import type { PreflightIssue, PreflightStatus } from "../types";
import { Status } from "./Icon";

export function needsSetup(setup: PreflightStatus | null | undefined): setup is PreflightStatus {
  return !!setup && setup.status === "needs_setup" && setup.issues.length > 0;
}

/** "Fix: ..." without a doubled prefix. */
export function fixText(issue: PreflightIssue): string {
  return issue.fix.replace(/^fix:\s*/i, "");
}

export function PreflightIssues({ setup, pipeline }: { setup: PreflightStatus; pipeline?: string }) {
  const n = setup.issues.length;
  return (
    <div className="preflight" role="status">
      <p className="preflight-lead">
        {pipeline ? `${pipeline} can't start yet` : "This pipeline can't start yet"}: {n} thing
        {n === 1 ? "" : "s"} to set up on this computer first. The pipeline itself is fine.
      </p>
      <ul className="preflight-list">
        {setup.issues.map((i, k) => (
          <li key={`${i.node ?? ""}:${i.kind}:${k}`}>
            <span className="preflight-msg">{i.message}</span>
            <span className="preflight-fix">Fix: {fixText(i)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The editor header's status: nothing when ready, "Needs setup" that opens the list. */
export function SetupBadge({ setup }: { setup: PreflightStatus | null | undefined }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  if (!needsSetup(setup)) return null;
  return (
    <span className="preflight-badge" ref={box}>
      <button
        type="button"
        className="link"
        aria-expanded={open}
        title="What this computer still needs before the pipeline can run"
        onClick={() => setOpen((o) => !o)}
      >
        <Status s="needs-review">Needs setup</Status>
      </button>
      {open && (
        <div className="preflight-pop">
          <PreflightIssues setup={setup} />
        </div>
      )}
    </span>
  );
}
