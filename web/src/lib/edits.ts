// Editing what an AI step wrote before approving it (spec 028). Pure: values in, values out.

export type Path = (string | number)[];

/** `value` with `next` at `path`; everything else is shared, nothing is changed in place. */
export function setAt(value: unknown, path: Path, next: unknown): unknown {
  if (!path.length) return next;
  const [k, ...rest] = path;
  if (Array.isArray(value)) return value.map((v, i) => (i === k ? setAt(v, rest, next) : v));
  const o = value as Record<string, unknown>;
  return Object.fromEntries(Object.entries(o).map(([key, v]) => [key, key === k ? setAt(v, rest, next) : v]));
}

export type Field = "text" | "number" | "yes-no" | "lines" | "items" | "fields" | "fixed";

/** How a value is edited. A list of one-line texts is one box, a line each. */
export function fieldKind(v: unknown): Field {
  if (typeof v === "string") return "text";
  if (typeof v === "number") return "number";
  if (typeof v === "boolean") return "yes-no";
  if (Array.isArray(v)) {
    if (v.length && v.every((x) => typeof x === "string" && !x.includes("\n") && x.trim())) return "lines";
    return v.length ? "items" : "fixed";
  }
  return v && typeof v === "object" && Object.keys(v).length ? "fields" : "fixed";
}

/** The items of a list typed one per line. */
export function itemsFrom(text: string): string[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean);
}

/** Whether a number box holds something that isn't a number (kept as NaN until it is one). */
export function hasBadNumber(v: unknown): boolean {
  if (typeof v === "number") return !Number.isFinite(v);
  if (v && typeof v === "object") return Object.values(v).some(hasBadNumber);
  return false;
}

export interface EditedPart {
  node: string;
  hash: string;
  value: unknown;
}

/** What to send with the approval: only the parts that really changed, by step. */
export function changedParts(before: EditedPart[], now: Record<string, unknown>): Record<string, { value: unknown; hash: string }> | undefined {
  const out: Record<string, { value: unknown; hash: string }> = {};
  for (const p of before) {
    if (p.hash in now && JSON.stringify(now[p.hash]) !== JSON.stringify(p.value)) out[p.node] = { value: now[p.hash], hash: p.hash };
  }
  return Object.keys(out).length ? out : undefined;
}
