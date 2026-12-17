// One signal for "runs changed" (phase 70): an approve, reject, start or retry, or a run view
// that saw its run move on. The run list, the Approvals page and the top-bar badges reload on it
// at once, so they never disagree with the run header for a polling interval.

export const RUNS_CHANGED_EVENT = "agentline:runs-changed";

/** Tell every view of the runs to reload now. */
export function runsChanged(): void {
  window.dispatchEvent(new Event(RUNS_CHANGED_EVENT));
}

/** Call `fn` whenever runs change; returns the unsubscribe. */
export function onRunsChanged(fn: () => void): () => void {
  window.addEventListener(RUNS_CHANGED_EVENT, fn);
  return () => window.removeEventListener(RUNS_CHANGED_EVENT, fn);
}

/** A run's state as the list shows it: a change in it is worth telling the other views. */
export function runStamp(run: { status: string; updated_at: number } | null | undefined): string {
  return run ? `${run.status}@${run.updated_at}` : "";
}

// A short confirmation after an action ("Rejected. summarize #2 stopped."), shown by <Toasts />
// in the app shell, so it survives the view that made it unmounting.
export const TOAST_EVENT = "agentline:toast";

export interface Toast {
  id: number;
  text: string;
  tone: "done" | "neutral" | "error";
}

let next = 1;

export function toast(text: string, tone: Toast["tone"] = "done"): void {
  window.dispatchEvent(new CustomEvent<Toast>(TOAST_EVENT, { detail: { id: next++, text, tone } }));
}

/** The confirmation after a gate decision. `runStatus`: the run's status read after approving;
 * the sentence about what happens next follows it (an approval of the last step ends the run),
 * and is left out when it isn't known. */
export function decisionToast(approve: boolean, runLabel: string, step?: string, runStatus?: string | null): string {
  const at = step ? ` at step ${step}` : "";
  if (!approve) return `Rejected ${runLabel}${at}. The run stopped.`;
  if (!runStatus) return `Approved ${runLabel}${at}.`;
  if (runStatus === "done") return `Approved ${runLabel}${at}. The run is done.`;
  if (["dead", "cancelled", "rejected"].includes(runStatus)) return `Approved ${runLabel}${at}.`;
  return `Approved ${runLabel}${at}. The run goes on.`;
}

/** The run's status after a decision, for decisionToast; null when it can't be read. */
export async function statusAfter(read: () => Promise<{ run: { status: string } }>): Promise<string | null> {
  try {
    return (await read()).run.status;
  } catch {
    return null;
  }
}
