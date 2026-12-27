// Run a list (spec 021): one pipeline started once per row. What the pages say about a list, and
// how many entries it takes elsewhere: one, whatever its size. The rows are read, matched and
// checked by the server (agentline/lists.py). Pure functions.
import type { Approval } from "../api";
import type { FileText } from "./files";
import type { FormValues } from "./startForm";
import type { FormQuestion, ListRef, PreflightStatus } from "../types";
import { formatCost } from "./runs";

export interface RowsRead {
  rows: string[][];
  /** the first row looks like column names (a guess) */
  header: boolean;
  how: How;
  notes: string[];
}

export type How = "table" | "lines" | "blocks";

export interface ListBody {
  pipeline: string;
  rows: string[][];
  header: boolean;
  /** question -> column; null lets the server match the names */
  mapping: Record<string, number> | null;
  /** the same answer for every row */
  shared: Record<string, unknown>;
}

export interface ListCheck {
  questions: FormQuestion[];
  columns: string[];
  mapping: Record<string, number>;
  rows: number;
  ready: number;
  problems: { row: number; text: string }[];
  more_problems: number;
  missing: string[];
  max_rows: number;
  estimate: { usd: number; each: number; from_runs: number } | null;
  /** why it can't start, in a sentence */
  stopped_by: string | null;
  setup?: PreflightStatus;
}

export interface ListCounts {
  total: number;
  done: number;
  working: number;
  needs_you: number;
  failed: number;
  rejected: number;
  cancelled: number;
  queued: number;
  left_out: number;
}

export interface ListSummary {
  id: string;
  flow: string;
  title: string;
  state: "active" | "paused" | "stopped" | "done";
  /** nothing more starts; runs may still be going */
  stopped: boolean;
  at_once: number;
  paused_because: "person" | "budget" | "setup" | "failing" | null;
  note: string | null;
  counts: ListCounts;
  cost_usd: number;
  created_by: string;
  created_at: number;
}

export interface ListRow {
  row: number;
  state: "queued" | "started" | "left-out";
  note: string | null;
  cells: string[];
  run_id: string | null;
  status: string | null;
  error: string | null;
  limit_wait: boolean;
  title: string | null;
}

export interface ListPage extends ListSummary {
  columns: string[];
  shared: Record<string, unknown>;
  waiting: { row: number; run_id: string; node_id: string }[];
  rows: ListRow[];
}

export const HOWS: { value: How; label: string }[] = [
  { value: "lines", label: "One per line" },
  { value: "blocks", label: "An empty line between them" },
  { value: "table", label: "A table" },
];

// -- one run per file ---------------------------------------------------------------------------
export const MAX_FILES = 200; // tables.MAX_ROWS
const MAX_CELL = 50_000; // tables.MAX_CELL
const MAX_CHARS = 2_000_000; // tables.MAX_CHARS

/** One file that holds the rows itself; anything else (a letter, a photo, several files) is a row
 * per file. */
export const holdsRows = (files: { name: string }[]) => files.length === 1 && /\.(xlsx|ods|csv|tsv|txt|md)$/i.test(files[0].name);

/** Why a file's text can't be one more row, or null. */
export function fileRefusal(name: string, text: string, before: { text: string }[]): string | null {
  if (!text.trim()) return `${name}: there is no text in this file.`;
  if (text.length > MAX_CELL) return `${name}: this is too long for a list (over ${MAX_CELL.toLocaleString("en-US")} characters). Use it in Start a run instead.`;
  if (before.reduce((n, f) => n + f.text.length, text.length) > MAX_CHARS) return `${name}: these files are too long together. Start a second list with the rest.`;
  return null;
}

/** The files as rows. The server gives the column Text to the pipeline's main question. */
export function rowsOfFiles(files: { name: string; text: string }[]): RowsRead {
  return { rows: [["File", "Text"], ...files.map((f) => [f.name, f.text])], header: true, how: "table", notes: [] };
}

/** GET /api/lists/{id}/again: a list as it was started. */
export interface ListAgain {
  pipeline: string;
  title: string;
  /** the column names first */
  rows: string[][];
  mapping: Record<string, number>;
  shared: Record<string, unknown>;
}

/** Files dropped on a box of Start a run, or an earlier list, on their way to Run a list. In
 * memory only, like a Seed (lib/startWith.ts). */
export interface HandedFiles {
  pipeline: string;
  /** the question the files answer; left out: the pipeline's main one */
  field?: string;
  files: FileText[];
  values?: FormValues;
  /** "Run again" of a list */
  again?: ListAgain;
}
let handed: HandedFiles | null = null;
let times = 0;
const waiting = new Set<() => void>();

export function handFiles(h: HandedFiles): void {
  handed = h;
  times++;
  waiting.forEach((tell) => tell());
}

/** How often something was handed over: Run a list starts afresh each time, also when it is
 * already open (the Chat is next to every page). */
export const handedTimes = (): number => times;
export function onHanded(tell: () => void): () => void {
  waiting.add(tell);
  return () => void waiting.delete(tell);
}

/** What was handed over for this pipeline, once. */
export function takeFiles(pipeline: string | undefined): HandedFiles | null {
  if (handed?.pipeline !== pipeline) return null; // the page is still on its way to that one
  const h = handed ?? null;
  handed = null;
  return h;
}

export const filesWord = (n: number) => `${n.toLocaleString("en-US")} ${n === 1 ? "file" : "files"}`;
export const rowsWord = (n: number) => `${n.toLocaleString("en-US")} ${n === 1 ? "row" : "rows"}`;
const runsWord = (n: number) => `${n.toLocaleString("en-US")} ${n === 1 ? "run" : "runs"}`;

/** "12 of 30 done, 2 need you, 1 failed". */
export function countsText(c: ListCounts): string {
  const parts = [`${c.done} of ${c.total - c.left_out} done`];
  if (c.needs_you) parts.push(`${c.needs_you} ${c.needs_you === 1 ? "needs" : "need"} you`);
  if (c.failed) parts.push(`${c.failed} failed`);
  if (c.rejected) parts.push(`${c.rejected} rejected`);
  if (c.cancelled) parts.push(`${c.cancelled} cancelled`);
  return parts.join(", ");
}

/** The status a list shows as, in the words and icons runs use. */
export function listStatus(l: Pick<ListSummary, "state" | "counts">): { s: string; word: string } {
  if (l.state === "paused") return { s: "needs-review", word: "Paused" };
  if (l.state === "stopped") return { s: "cancelled", word: "Stopped" };
  if (l.state === "done") return l.counts.failed ? { s: "dead", word: `${l.counts.failed} failed` } : { s: "done", word: "Done" };
  if (l.counts.needs_you && !l.counts.working && !l.counts.queued) return { s: "waiting", word: "Waiting for you" };
  return { s: "running", word: "In progress" };
}

export const isOpen = (l: Pick<ListSummary, "state">) => l.state === "active" || l.state === "paused";

/** The lists the Runs panel shows above the runs: unfinished ones, then the newest. */
export function shownLists(lists: ListSummary[], now = Date.now() / 1000, n = 5): ListSummary[] {
  const recent = lists.filter((l) => isOpen(l) || now - l.created_at < 7 * 86400);
  return [...recent.filter(isOpen), ...recent.filter((l) => !isOpen(l))].slice(0, n);
}

/** What Start says it will do. */
export function startWords(c: Pick<ListCheck, "ready" | "rows">, bad: number): string {
  return bad ? `Start ${runsWord(c.ready)} without the ${bad === 1 ? "other row" : `other ${bad}`}` : `Start ${runsWord(c.ready)}`;
}

export function estimateText(e: ListCheck["estimate"]): string {
  if (!e) return "What it costs isn't known yet: this pipeline has too few finished runs to go by.";
  return `About ${formatCost(e.usd)}, going by its last ${e.from_runs} runs. A guess, not a limit.`;
}

/** One column of the preview: a question, where its answer comes from. */
export function previewRows(body: Pick<ListBody, "rows" | "header">, n = 5): string[][] {
  return body.rows.slice(body.header ? 1 : 0, (body.header ? 1 : 0) + n);
}

/** Take a column for a question (null: none). A column answers one question only. */
export function withColumn(mapping: Record<string, number>, question: string, column: number | null): Record<string, number> {
  const next = Object.fromEntries(Object.entries(mapping).filter(([q, c]) => q !== question && c !== column));
  return column === null ? next : { ...next, [question]: column };
}

// -- one entry per list ---------------------------------------------------------------------------
export type Asking = { kind: "one"; a: Approval } | { kind: "list"; list: ListRef; all: Approval[] };

/** Approvals as entries: a list's go together, by row, where its first one stood. */
export function grouped(approvals: Approval[]): Asking[] {
  const out: Asking[] = [];
  const lists = new Map<string, Approval[]>();
  for (const a of approvals) {
    if (!a.list) {
      out.push({ kind: "one", a });
      continue;
    }
    const all = lists.get(a.list.id);
    if (all) all.push(a);
    else {
      const first = [a];
      lists.set(a.list.id, first);
      out.push({ kind: "list", list: a.list, all: first });
    }
  }
  for (const all of lists.values()) all.sort((x, y) => (x.list?.row ?? 0) - (y.list?.row ?? 0));
  return out;
}

/** The next run of the list that waits for a person after this row, starting over at the top;
 * null when no other one waits. */
export function nextWaiting(waiting: ListPage["waiting"], row: number, run?: string): ListPage["waiting"][number] | null {
  const others = waiting.filter((w) => w.run_id !== run);
  return others.find((w) => w.row > row) ?? others[0] ?? null;
}

/** The rows a filter shows. */
export const SHOW_ROWS = [
  { value: "", label: "All rows" },
  { value: "needs", label: "Need you" },
  { value: "failed", label: "Failed" },
  { value: "done", label: "Done" },
];

export function filterRows(rows: ListRow[], show: string): ListRow[] {
  if (show === "needs") return rows.filter((r) => r.status === "waiting" || r.status === "needs-review");
  if (show === "failed") return rows.filter((r) => r.status === "dead" || r.state === "left-out");
  if (show === "done") return rows.filter((r) => r.status === "done");
  return rows;
}

/** The list a run belongs to, from its dedupe key (`list:<list>:<row>`). */
export function listOfRun(dedupeKey: string | null | undefined): string | null {
  return /^list:([^:]+):/.exec(dedupeKey ?? "")?.[1] ?? null;
}

/** Rows as the Chat gives them (an object each) as the server reads them: columns and cells. */
export function listFromRows(pipeline: string, rows: Record<string, unknown>[], shared: Record<string, unknown> = {}): ListBody {
  const names = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  const cell = (v: unknown) => (v == null ? "" : typeof v === "string" ? v : typeof v === "object" ? JSON.stringify(v) : String(v));
  return {
    pipeline,
    rows: [names, ...rows.map((r) => names.map((n) => cell(r[n])))],
    header: true,
    mapping: Object.fromEntries(names.map((n, i) => [n, i])),
    shared,
  };
}
