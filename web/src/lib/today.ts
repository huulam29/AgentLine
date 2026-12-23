// The Today page (phase 88): what each part shows, from requests other pages already make.
import type { Approval } from "../api";
import type { PipelineSummary, RunRow } from "../types";
import type { ScheduledRow } from "./schedules";

export const FINISHED = ["done", "dead", "rejected", "cancelled"];
export const GOING = ["pending", "running", "failed"];

export interface Today {
  approvals: Approval[];
  /** stopped until a person looks (needs-review), without the runs waiting for approval above */
  stuck: RunRow[];
  going: RunRow[];
  finished: RunRow[];
}

/** Sort runs into the page's parts. `waiting` has runs that wait for something outside too: they
 * go on by themselves, so they count as going. */
export function sortRuns(approvals: Approval[], unfinished: RunRow[], finished: RunRow[]): Today {
  const asked = new Set(approvals.map((a) => a.run_id));
  const rest = unfinished.filter((r) => !asked.has(r.id));
  return {
    approvals: [...approvals].sort((a, b) => (a.waiting_since ?? 0) - (b.waiting_since ?? 0)),
    stuck: rest.filter((r) => r.status === "needs-review"),
    going: rest.filter((r) => r.status !== "needs-review"),
    finished,
  };
}

/** The line at the top of the page. */
export function headline(t: Today, problems: number): string {
  const needs = t.approvals.length + t.stuck.length + problems;
  if (needs) return needs === 1 ? "One thing needs you" : `${needs} things need you`;
  if (t.going.length) return t.going.length === 1 ? "One run is in progress" : `${t.going.length} runs are in progress`;
  return "You're all caught up";
}

/** The next planned starts across all schedules, soonest first. */
export function comingUp(rows: ScheduledRow[], n = 4): { row: ScheduledRow; at: string }[] {
  return rows
    .filter((r) => r.enabled)
    .flatMap((row) => row.next.map((at) => ({ row, at })))
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
    .slice(0, n);
}

/** The pipelines to start from here: the ones run last first, then the others. */
export function toStart(pipelines: PipelineSummary[], latest: RunRow[], n = 5): PipelineSummary[] {
  const when = new Map(latest.map((r) => [r.flow, r.created_at]));
  return [...pipelines].sort((a, b) => (when.get(b.pipeline ?? "") ?? 0) - (when.get(a.pipeline ?? "") ?? 0)).slice(0, n);
}
