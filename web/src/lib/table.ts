// Results as tables (phase 83): a list of flat objects ([{task, owner, due}, …]) shows as a table
// and saves as CSV. Pure functions.

import { inlineText, parseMarkdown } from "./markdown";
import { fieldLabel } from "./words";

export interface DataTable {
  keys: string[];
  /** a cell is a plain value or a short list of texts */
  rows: unknown[][];
}

const MAX_COLUMNS = 8;
const MAX_CELL = 600;

function isCell(v: unknown): boolean {
  if (typeof v === "string") return v.length <= MAX_CELL;
  if (v === null || v === undefined || typeof v !== "object") return true;
  return Array.isArray(v) && v.every((x) => typeof x === "string" || typeof x === "number") && v.join("").length <= MAX_CELL;
}

/** A list of objects with plain fields as a table; null when it reads better as a list. */
export function asTable(value: unknown): DataTable | null {
  if (!Array.isArray(value) || !value.length) return null;
  const keys: string[] = [];
  for (const row of value) {
    if (!row || typeof row !== "object" || Array.isArray(row)) return null;
    for (const [k, v] of Object.entries(row as Record<string, unknown>)) {
      if (!isCell(v)) return null;
      if (!keys.includes(k)) keys.push(k);
    }
  }
  if (keys.length < 2 || keys.length > MAX_COLUMNS) return null;
  return { keys, rows: value.map((r) => keys.map((k) => (r as Record<string, unknown>)[k])) };
}

export function cellText(v: unknown, join = "; "): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return Array.isArray(v) ? v.map(String).join(join) : String(v);
}

/** A date, time, amount or number: it stays on one line. */
export function isFigure(v: unknown): boolean {
  return typeof v === "number" || (typeof v === "string" && v.length <= 16 && /\d/.test(v) && /^[\d\s.,:/%$€£¥+-]+$/.test(v));
}

/** A table as Markdown, for Copy and Save. */
export function tableMarkdown(t: DataTable): string {
  const line = (cells: string[]) => `| ${cells.map((c) => c.trim().replace(/\|/g, "\\|").replace(/\r?\n/g, "<br>")).join(" | ")} |`;
  return [line(t.keys.map(fieldLabel)), line(t.keys.map(() => "---")), ...t.rows.map((r) => line(r.map((c) => cellText(c))))].join("\n");
}

export interface NamedTable {
  title: string;
  rows: string[][];
}

/** Every table in a result: lists of flat objects, and Markdown tables inside texts. */
export function tablesIn(value: unknown, title = "Table"): NamedTable[] {
  const t = asTable(value);
  if (t) return [{ title, rows: [t.keys.map(fieldLabel), ...t.rows.map((r) => r.map((c) => cellText(c, "\n")))] }];
  if (typeof value === "string") {
    if (!value.includes("|")) return [];
    return parseMarkdown(value).flatMap((b) =>
      b.t === "table" ? [{ title, rows: [b.head.map(inlineText), ...b.rows.map((r) => r.map(inlineText))] }] : [],
    );
  }
  if (Array.isArray(value)) return value.flatMap((v) => tablesIn(v, title));
  if (!value || typeof value !== "object") return [];
  return Object.entries(value).flatMap(([k, v]) => tablesIn(v, fieldLabel(k)));
}

/** RFC 4180 with a byte order mark, so Excel reads accents. Text that a spreadsheet would run as
 * a formula gets a leading apostrophe: results can quote text from strangers. */
export function toCsv(rows: string[][]): string {
  const cell = (v: string) => {
    const s = /^[=+\-@\t\r]/.test(v) && !/^[+-]?[\d.,]+%?$/.test(v) ? `'${v}` : v;
    return /[",\n\r;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return `\uFEFF${rows.map((r) => r.map(cell).join(",")).join("\r\n")}\r\n`;
}
