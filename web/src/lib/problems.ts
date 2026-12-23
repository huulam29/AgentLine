// The Problems page's rows (spec 030): the same failure once, with every time it happened. The
// server says which problems are the same (`group`, agentline.issues.group_of).
import type { IssueRecord } from "../api";

export interface ProblemRow {
  /** the one that happened last: its title, status and error stand for all */
  latest: IssueRecord;
  /** newest first, `latest` included */
  all: IssueRecord[];
}

export function problemRows(issues: IssueRecord[]): ProblemRow[] {
  const rows = new Map<string, IssueRecord[]>();
  for (const i of issues) {
    const key = i.group ?? `#${i.number}`;
    const row = rows.get(key);
    if (row) row.push(i);
    else rows.set(key, [i]);
  }
  return [...rows.values()]
    .map((all) => all.sort((a, b) => seen(b) - seen(a) || b.number - a.number))
    .map((all) => ({ latest: all[0], all }))
    .sort((a, b) => b.latest.updated_at - a.latest.updated_at);
}

/** When it last happened (a note or a new status doesn't count). */
const seen = (i: IssueRecord) => i.last_seen ?? i.updated_at;

/** How often a row's problem happened: runs, and retries of one run that failed again. */
export const timesOf = (r: ProblemRow) => r.all.reduce((n, i) => n + Math.max(1, i.occurrences ?? 1), 0);
