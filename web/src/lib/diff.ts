// A small diff (LCS): of lines for the History and assistant "Show changes" views, and of any list
// (words, for Compare: lib/compare.ts).

export type DiffLine = { op: " " | "+" | "-"; text: string };

const MAX_CELLS = 4_000_000; // beyond this (2000 x 2000 lines), a plain replace is shown

export interface DiffItem {
  op: " " | "+" | "-";
  /** where it is in `a` (kept or removed) */
  a?: number;
  /** where it is in `b` (kept or added) */
  b?: number;
}

/** The shortest way from list `a` to list `b` (LCS): each item kept, removed or added. Null when
 * the changed middle is larger than `maxCells` (its length in `a` times its length in `b`). */
export function listDiff(a: string[], b: string[], maxCells = MAX_CELLS): DiffItem[] | null {
  // trim the common head and tail first: most edits are small
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--;
    endB--;
  }
  const n = endA - start;
  const m = endB - start;
  if (n * m > maxCells) return null;
  // lcs[i * w + j] = LCS length of a[start+i:endA] and b[start+j:endB]
  const w = m + 1;
  const lcs = new Uint32Array((n + 1) * w);
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i * w + j] =
        a[start + i] === b[start + j] ? lcs[(i + 1) * w + j + 1] + 1 : Math.max(lcs[(i + 1) * w + j], lcs[i * w + j + 1]);
    }
  }
  const out: DiffItem[] = [];
  for (let k = 0; k < start; k++) out.push({ op: " ", a: k, b: k });
  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && a[start + i] === b[start + j]) out.push({ op: " ", a: start + i++, b: start + j++ });
    else if (j >= m || (i < n && lcs[(i + 1) * w + j] >= lcs[i * w + j + 1])) out.push({ op: "-", a: start + i++ });
    else out.push({ op: "+", b: start + j++ });
  }
  for (let k = 0; endA + k < a.length; k++) out.push({ op: " ", a: endA + k, b: endB + k });
  return out;
}

export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split("\n");
  const b = after.split("\n");
  const items = listDiff(a, b);
  if (items) return items.map((x) => ({ op: x.op, text: x.a !== undefined ? a[x.a] : b[x.b!] }));
  return [...a.map((text) => ({ op: "-" as const, text })), ...b.map((text) => ({ op: "+" as const, text }))];
}

/** Changed lines with `context` unchanged lines around them; gaps become null. */
export function withContext(lines: DiffLine[], context = 3): (DiffLine | null)[] {
  const keep = new Array<boolean>(lines.length).fill(false);
  lines.forEach((l, k) => {
    if (l.op === " ") return;
    for (let d = -context; d <= context; d++) if (k + d >= 0 && k + d < lines.length) keep[k + d] = true;
  });
  const out: (DiffLine | null)[] = [];
  lines.forEach((l, k) => {
    if (keep[k]) out.push(l);
    else if (out[out.length - 1] !== null) out.push(null); // one marker per hidden run
  });
  return out;
}

export function diffStats(lines: DiffLine[]): { added: number; removed: number } {
  return {
    added: lines.filter((l) => l.op === "+").length,
    removed: lines.filter((l) => l.op === "-").length,
  };
}
