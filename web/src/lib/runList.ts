// The run list (phase 81): what a row says, its filter, day groups and paging. Pure, except the
// small store that keeps the filter while the person moves between pages.
import { useSyncExternalStore } from "react";
import type { RunPage, RunRow } from "../types";
import { ago, pipelineTitle } from "./approvals";
import { runName } from "./words";

/** How many runs one page brings, and the most one refresh reads again. */
export const PAGE = 50;
export const MAX_REFRESH = 200;

// -- names ----------------------------------------------------------------------------------------
type Named = { flow: string | null; number?: number | null; title?: string | null };

/** "Summarize and approve #23". */
export function runLabel(r: Pick<Named, "flow" | "number">): string {
  return runName(pipelineTitle(r.flow), r.number ?? undefined);
}

/** What a run is called: its title, else its pipeline and number. */
export function runTitle(r: Named): string {
  return r.title || runLabel(r);
}

/** The line under the title; without a title the pipeline is already the first line. */
export function runSubtitle(r: Named, when: string): string {
  return r.title ? `${runLabel(r)} · ${when}` : when;
}

// -- filter ---------------------------------------------------------------------------------------
export interface RunFilter {
  q: string;
  /** a SHOWS value */
  show: string;
  /** a pipeline's `name:`, "" for all */
  pipeline: string;
}

export const NO_FILTER: RunFilter = { q: "", show: "", pipeline: "" };

export const SHOWS: { value: string; label: string; statuses: string[] }[] = [
  { value: "", label: "All runs", statuses: [] },
  { value: "going", label: "In progress", statuses: ["pending", "running", "failed"] },
  { value: "waiting", label: "Waiting or needs you", statuses: ["waiting", "needs-review"] },
  { value: "done", label: "Done", statuses: ["done"] },
  { value: "failed", label: "Failed", statuses: ["dead"] },
  { value: "rejected", label: "Rejected", statuses: ["rejected"] },
  { value: "cancelled", label: "Cancelled", statuses: ["cancelled"] },
  { value: "archived", label: "Archived", statuses: [] },
];

export const isFiltered = (f: RunFilter): boolean => Boolean(f.q.trim() || f.show || f.pipeline);

export function searchParams(f: RunFilter, limit = PAGE, cursor?: string | null): string {
  const p = new URLSearchParams();
  if (f.q.trim()) p.set("q", f.q.trim());
  const statuses = SHOWS.find((s) => s.value === f.show)?.statuses ?? [];
  if (statuses.length) p.set("status", statuses.join(","));
  if (f.show === "archived") p.set("archived", "true");
  if (f.pipeline) p.set("pipeline", f.pipeline);
  // with nothing asked for, a list is one entry (RunList shows it), not a row per run
  if (!isFiltered(f)) p.set("lists", "apart");
  if (cursor) p.set("cursor", cursor);
  p.set("limit", String(limit));
  return p.toString();
}

/** The filter in `#/runs?q=travel&show=done`; null for a hash that doesn't carry one. */
export function filterFromHash(hash: string): RunFilter | null {
  const m = /^#\/runs\?(.*)$/.exec(hash);
  if (!m) return null;
  const p = new URLSearchParams(m[1]);
  const show = p.get("show") ?? "";
  return {
    q: p.get("q") ?? "",
    show: SHOWS.some((s) => s.value === show) ? show : "",
    pipeline: p.get("pipeline") ?? "",
  };
}

export function hashForFilter(f: RunFilter): string {
  const p = new URLSearchParams(Object.entries(f).filter(([, v]) => v));
  return `#/runs?${p.toString()}`;
}

/** Open the Runs list with this filter (the Chat's find_runs). */
export function openRuns(f: RunFilter): void {
  window.location.hash = hashForFilter(f);
}

let filter = NO_FILTER;
const listeners = new Set<() => void>();
export function setRunFilter(change: Partial<RunFilter>): void {
  filter = { ...filter, ...change };
  listeners.forEach((l) => l());
}
export function useRunFilter(): RunFilter {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => filter,
  );
}

/** What an empty list says. */
export function emptyWords(f: RunFilter, catchingUp: boolean): string {
  if (!isFiltered(f)) return "No runs yet.";
  if (f.q.trim() && catchingUp) return "Nothing found yet. Older runs are still being read.";
  if (f.show === "archived" && !f.q.trim() && !f.pipeline) return "No archived runs.";
  return f.q.trim() ? `Nothing matches "${f.q.trim()}".` : "No runs like that.";
}

// -- groups ---------------------------------------------------------------------------------------
export interface DayGroup {
  key: string;
  label: string;
  rows: RunRow[];
}

const dayOf = (ms: number) => {
  const d = new Date(ms);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
};

function dayLabel(day: Date, now: number): string {
  const days = Math.round((dayOf(now).getTime() - day.getTime()) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  const sameYear = day.getFullYear() === new Date(now).getFullYear();
  return day.toLocaleDateString(undefined, {
    ...(days < 7 ? { weekday: "long" } : {}),
    day: "numeric",
    month: "long",
    ...(sameYear ? {} : { year: "numeric" }),
  });
}

/** Rows (newest first) under a heading per day. */
export function dayGroups(rows: RunRow[], now = Date.now()): DayGroup[] {
  const out: DayGroup[] = [];
  for (const r of rows) {
    const day = dayOf(r.created_at * 1000);
    const label = dayLabel(day, now);
    const last = out[out.length - 1];
    if (last?.label === label) last.rows.push(r);
    else out.push({ key: `${day.getTime()}`, label, rows: [r] });
  }
  return out;
}

/** When a run started, for its second line: under a day heading the time is enough. */
export function rowWhen(r: Pick<RunRow, "created_at">, grouped: boolean, now = Date.now()): string {
  const at = r.created_at * 1000;
  if (!grouped || dayOf(at).getTime() === dayOf(now).getTime()) return ago(r.created_at, now);
  return new Date(at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

// -- paging ---------------------------------------------------------------------------------------
export interface Listed {
  runs: RunRow[];
  pinned: RunRow[];
  pipelines: string[];
  next: string | null;
  catchingUp: boolean;
}

export const EMPTY: Listed = { runs: [], pinned: [], pipelines: [], next: null, catchingUp: false };

const older = (a: RunRow, b: RunRow) => a.created_at - b.created_at || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** The list after "Show more". */
export function addPage(list: Listed, page: RunPage): Listed {
  const have = new Set(list.runs.map((r) => r.id));
  return {
    ...list,
    runs: [...list.runs, ...page.runs.filter((r) => !have.has(r.id))],
    next: page.next_cursor,
    catchingUp: page.catching_up,
  };
}

/** The list after a refresh of its newest part: what the refresh covers is replaced, the older
 * rows loaded with "Show more" stay. */
export function refreshed(list: Listed, page: RunPage): Listed {
  const last = page.runs[page.runs.length - 1];
  const pins = new Set(page.pinned.map((r) => r.id));
  const tail = page.next_cursor && last ? list.runs.filter((r) => older(r, last) < 0 && !pins.has(r.id)) : [];
  return {
    runs: [...page.runs, ...tail],
    pinned: page.pinned,
    pipelines: page.pipelines ?? list.pipelines,
    next: tail.length ? list.next : page.next_cursor,
    catchingUp: page.catching_up,
  };
}

/** How many rows the next refresh reads: all that are shown, within bounds. */
export const refreshSize = (list: Listed): number => Math.min(MAX_REFRESH, Math.max(PAGE, list.runs.length));

// -- tidying up -----------------------------------------------------------------------------------
/** Why a run can't be archived, or null when it can. */
export function archiveProblem(r: Pick<RunRow, "terminal" | "status">): string | null {
  if (r.terminal) return null;
  return r.status === "waiting" || r.status === "needs-review"
    ? "This run is waiting. Finish or cancel it first."
    : "This run is still going.";
}

/** The confirmation after archiving (or bringing back) `changed` runs. */
export function archivedWords(changed: number, skipped: { reason: string }[], archived: boolean): string {
  const runs = `${changed} run${changed === 1 ? "" : "s"}`;
  const done = archived ? `Archived ${runs}. Find them under Archived.` : `Brought back ${runs}.`;
  if (!skipped.length) return changed === 1 && archived ? "Archived. Find it under Archived." : done;
  return changed ? `${done} ${skipped.length} couldn't be: ${skipped[0].reason}` : skipped[0].reason;
}

/** What the person confirms before runs are deleted for good. `title`: of the only one. */
export function deleteQuestion(count: number, title: string): string {
  const what = count === 1 ? `"${title}"` : `${count} runs`;
  const its = count === 1 ? "Its" : "Their";
  return (
    `Delete ${what} for good? ${its} input, results, notes and messages are removed from this computer. This can't be undone.\n\n` +
    "Not removed: files a run saved, email it sent, Chat conversations and backups you made earlier. The cost still counts in Costs."
  );
}

/** The message after deleting `deleted` runs. */
export function deletedWords(deleted: number, skipped: { reason: string }[]): string {
  if (!deleted) return skipped[0]?.reason ?? "Nothing was deleted.";
  const done = deleted === 1 ? "Deleted the run for good." : `Deleted ${deleted} runs for good.`;
  return skipped.length ? `${done} ${skipped.length} couldn't be: ${skipped[0].reason}` : done;
}
