// Comparing two runs (phase 90): their input and result part by part, the words only one of them
// has, which version of the pipeline each used, and one sentence that says what differs. Pure.
import type { RunDetail } from "../types";
import { pipelineTitle } from "./approvals";
import { listDiff } from "./diff";
import { plainText } from "./exports";
import { formatDuration, type RunMetrics } from "./feedback";
import { formatCost } from "./runs";
import { asTable, cellText } from "./table";
import { fieldLabel, listWords } from "./words";

// -- the address ----------------------------------------------------------------------------------
export const compareHash = (a: string, b: string): string => `#/compare/${encodeURIComponent(a)}/${encodeURIComponent(b)}`;

export function openCompare(a: string, b: string): void {
  window.location.hash = compareHash(a, b);
}

/** The older run first, whatever the order in the address. */
export function inOrder<T extends { run: { created_at: number } }>(x: T, y: T): [T, T] {
  return y.run.created_at < x.run.created_at ? [y, x] : [x, y];
}

// -- words ----------------------------------------------------------------------------------------
export interface Piece {
  text: string;
  /** only this side has it */
  only: boolean;
}

export interface WordDiff {
  a: Piece[];
  b: Piece[];
  /** so little in common that marking the words says nothing */
  rewritten: boolean;
}

const MAX_WORD_CELLS = 2_250_000; // 1500 x 1500 changed words; beyond, whole lines are compared
const MAX_LINE_CELLS = 1_000_000;
// languages written without spaces are compared by character
const TOKENS = /\s+|[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Thai}]\p{M}*|[\p{L}\p{N}\p{M}'’]+|[^\s\p{L}\p{N}]/gu;

const isSpace = (t: string) => !t.trim();

function pieces(tokens: string[], only: Set<number>): Piece[] {
  const out: Piece[] = [];
  tokens.forEach((text, i) => {
    // a space belongs to the words around it, so a changed phrase is one mark
    const marked = isSpace(text) ? !text.includes("\n") && only.has(i - 1) && only.has(i + 1) : only.has(i);
    const last = out[out.length - 1];
    if (last && last.only === marked) last.text += text;
    else out.push({ text, only: marked });
  });
  return out;
}

export function wordDiff(a: string, b: string): WordDiff {
  if (a === b) return { a: [{ text: a, only: false }], b: [{ text: b, only: false }], rewritten: false };
  const run = (x: string[], y: string[], cells: number): WordDiff | null => {
    const at = (ts: string[]) => ts.flatMap((t, i) => (isSpace(t) ? [] : [i]));
    const [ia, ib] = [at(x), at(y)];
    const items = listDiff(ia.map((i) => x[i]), ib.map((i) => y[i]), cells);
    if (!items) return null;
    const onlyA = new Set(items.filter((d) => d.op === "-").map((d) => ia[d.a!]));
    const onlyB = new Set(items.filter((d) => d.op === "+").map((d) => ib[d.b!]));
    const words = (ts: string[], idx: number[]) => idx.filter((i) => /[\p{L}\p{N}]/u.test(ts[i]));
    const [wa, wb] = [words(x, ia), words(y, ib)];
    const kept = wa.filter((i) => !onlyA.has(i)).length;
    const most = Math.max(wa.length, wb.length);
    return { a: pieces(x, onlyA), b: pieces(y, onlyB), rewritten: Math.min(wa.length, wb.length) >= 8 && kept / most < 0.3 };
  };
  const words = (s: string) => s.match(TOKENS) ?? [];
  const lines = (s: string) => s.split(/(\n)/).filter(Boolean);
  return (
    run(words(a), words(b), MAX_WORD_CELLS) ??
    run(lines(a), lines(b), MAX_LINE_CELLS) ?? { a: [{ text: a, only: false }], b: [{ text: b, only: false }], rewritten: true }
  );
}

// -- parts ----------------------------------------------------------------------------------------
/** A value as text to compare: no Markdown marks, a list a line per item, a table a line per row. */
export function compareText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return plainText(value).trim();
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value !== "object") return String(value);
  if (Array.isArray(value)) {
    const t = asTable(value);
    if (t)
      return t.rows
        .map((r) => `• ${r.flatMap((c, i) => (cellText(c) ? [`${fieldLabel(t.keys[i])}: ${cellText(c, ", ")}`] : [])).join("; ")}`)
        .join("\n");
    return value.map((v) => `• ${compareText(v).replace(/\n/g, "\n  ")}`).join("\n");
  }
  return Object.entries(value)
    .filter(([, v]) => compareText(v))
    .map(([k, v]) => {
      const text = compareText(v);
      return `${fieldLabel(k)}:${text.includes("\n") ? "\n" : " "}${text}`;
    })
    .join("\n");
}

/** One output of a run (or its input), as read. */
export interface Part {
  name: string;
  value: unknown;
}

interface Field {
  key: string;
  label: string;
  text: string;
}

function fields(parts: Part[], many: boolean, whole: string): Field[] {
  return parts.flatMap((p) => {
    const v = p.value;
    const flat = v && typeof v === "object" && !Array.isArray(v) ? Object.entries(v as Record<string, unknown>) : null;
    if (!flat) return [{ key: p.name, label: many ? fieldLabel(p.name) : whole, text: compareText(v) }];
    return flat.map(([k, x]) => ({
      key: `${p.name}.${k}`,
      label: many ? `${fieldLabel(p.name)}: ${fieldLabel(k)}` : fieldLabel(k),
      text: compareText(x),
    }));
  });
}

export interface FieldPair {
  key: string;
  label: string;
  kind: "same" | "changed" | "only-a" | "only-b";
  a: string;
  b: string;
}

/** Every field of both sides, in the first side's order, then what only the second has. A field
 * that is empty on one side counts as not there; empty on both is left out. */
export function pairFields(a: Part[], b: Part[], whole = "Result"): FieldPair[] {
  const many = new Set([...a, ...b].map((p) => p.name)).size > 1;
  const fa = fields(a, many, whole);
  const fb = fields(b, many, whole);
  const later = new Map(fb.map((f) => [f.key, f]));
  const first = new Set(fa.map((f) => f.key));
  return [
    ...fa.map((f) => ({ key: f.key, label: f.label, a: f.text, b: later.get(f.key)?.text ?? "" })),
    ...fb.filter((f) => !first.has(f.key)).map((f) => ({ key: f.key, label: f.label, a: "", b: f.text })),
  ].flatMap((f): FieldPair[] => {
    if (!f.a && !f.b) return [];
    return [{ ...f, kind: f.a === f.b ? "same" : !f.b ? "only-a" : !f.a ? "only-b" : "changed" }];
  });
}

export function inputParts(payload: unknown): Part[] {
  if (payload === null || payload === undefined) return [];
  return [{ name: "input", value: payload }];
}

/** A run's input side by side. */
export function pairInputs(a: unknown, b: unknown): FieldPair[] {
  return pairFields(inputParts(a), inputParts(b), "Input").map((f) =>
    f.key === "input.feedback" ? { ...f, label: "Feedback on the earlier try" } : f,
  );
}

// -- which version of the pipeline ----------------------------------------------------------------
export interface Commit {
  commit: string;
  at: number;
  message: string;
}

export interface Version extends Commit {
  /** the newest saved one */
  current: boolean;
  /** false: files changed outside Studio before the next save, at a time nobody knows */
  sure: boolean;
}

// what the engine calls the save it makes of files it finds changed ("before edit")
const FOUND = /^before /;

/** The saved version a run started with: the newest one not younger than the run. `commits` are
 * newest first. */
export function versionAt(commits: Commit[], started: number): Version | null {
  let i = commits.findIndex((c) => c.at <= started);
  if (i < 0) {
    // older than the first save: that one holds the files as they were until then
    i = commits.length - 1;
    if (i < 0 || !FOUND.test(commits[i].message)) return null;
    return { ...commits[i], current: i === 0, sure: true };
  }
  return { ...commits[i], current: i === 0, sure: !(i > 0 && FOUND.test(commits[i - 1].message)) };
}

export type VersionKind = "same" | "changed" | "steps-differ" | "unknown";

export interface VersionPair {
  kind: VersionKind;
  words: string;
}

/** How the versions relate. `files`: how many files differ between them, once known. */
export function pairVersions(a: Version | null, b: Version | null, sameSteps: boolean, files: number | null): VersionPair {
  if (a && b && a.commit !== b.commit && files !== 0) {
    const maybe = a.sure && b.sure ? "" : " Files were also edited outside Studio around then, so a run may have used something in between.";
    return { kind: "changed", words: `The pipeline was changed between the two runs.${maybe}` };
  }
  if (!sameSteps) return { kind: "steps-differ", words: "The steps were different, but the version of one of the runs wasn't kept." };
  if (a && b)
    return a.sure && b.sure
      ? { kind: "same", words: "Both used the same version of the pipeline." }
      : { kind: "unknown", words: "Both had the same steps. Files were edited outside Studio around then, so the instructions may have differed." };
  return { kind: "unknown", words: "Both had the same steps. Whether the instructions changed isn't known: no saved versions from then." };
}

// -- facts ----------------------------------------------------------------------------------------
export interface Fact {
  label: string;
  a: string;
  b: string;
}

function rating(m: RunMetrics | null): string {
  if (!m) return "–";
  const { up, down } = m.feedback;
  if (!up && !down) return "Not rated";
  return [up ? `${up === 1 ? "" : `${up} x `}Good` : "", down ? `${down === 1 ? "" : `${down} x `}Not good` : ""].filter(Boolean).join(", ");
}

/** The AI model(s) each step used, for the steps where either run used one. */
export function modelFacts(a: RunMetrics | null, b: RunMetrics | null): Fact[] {
  const of = (m: RunMetrics | null, node: string) => m?.nodes.find((n) => n.node === node)?.models.join(", ") ?? "";
  const nodes = [...new Set([...(a?.nodes ?? []), ...(b?.nodes ?? [])].filter((n) => n.models.length).map((n) => n.node))];
  return nodes.map((n) => ({ label: `AI model for ${fieldLabel(n)}`, a: of(a, n) || "Not used", b: of(b, n) || "Not used" }));
}

export function factRows(a: RunMetrics | null, b: RunMetrics | null): Fact[] {
  const time = (s: number | undefined) => (s === undefined ? "–" : formatDuration(s));
  return [
    { label: "Time the steps worked", a: time(a?.totals.work_s), b: time(b?.totals.work_s) },
    { label: "From start to finish", a: time(a?.wall_s), b: time(b?.wall_s) },
    { label: "Cost", a: formatCost(a?.cost_usd), b: formatCost(b?.cost_usd) },
    { label: "Rating", a: rating(a), b: rating(b) },
    ...modelFacts(a, b),
  ];
}

// -- the sentence ---------------------------------------------------------------------------------
export interface Compared {
  a: RunDetail;
  b: RunDetail;
  input: FieldPair[];
  result: FieldPair[];
  metricsA: RunMetrics | null;
  metricsB: RunMetrics | null;
  version: VersionPair;
}

function resultClause(result: FieldPair[]): string {
  const hasA = result.some((f) => f.a);
  const hasB = result.some((f) => f.b);
  if (!hasA && !hasB) return "neither run has a result";
  if (!hasA || !hasB) return `only the ${hasA ? "earlier" : "later"} run has a result`;
  const n = result.filter((f) => f.kind !== "same").length;
  if (!n) return "the results are the same";
  if (result.length === 1) return "the results are different";
  if (n === result.length) return "every part of the result is different";
  return `${n} of ${result.length} parts of the result ${n === 1 ? "is" : "are"} different`;
}

/** What differs, in one plain sentence. */
export function summarySentence(c: Compared): string {
  const changed = c.input.filter((f) => f.kind !== "same").map((f) => f.label.toLowerCase());
  const input = !changed.length
    ? "The input was the same"
    : c.input.every((f) => f.kind !== "same") || changed.length > 3
      ? "The input was different"
      : changed.length === 1 && changed[0].startsWith("feedback on")
        ? "The later run also got feedback on the earlier try"
        : `The input differed in ${listWords(changed)}`;
  const result = resultClause(c.result);
  const same = result === "the results are the same";
  const join = !changed.length === same ? "and" : "but";
  const first =
    c.a.run.flow !== c.b.run.flow
      ? `These are runs of different pipelines (${pipelineTitle(c.a.run.flow)} and ${pipelineTitle(c.b.run.flow)}), and ${result}`
      : `${input}, ${join} ${result}`;

  const later: string[] = [];
  if (c.a.run.flow === c.b.run.flow && (c.version.kind === "changed" || c.version.kind === "steps-differ"))
    later.push("used another version of the pipeline");
  if (modelFacts(c.metricsA, c.metricsB).some((f) => f.a !== f.b && f.a !== "Not used" && f.b !== "Not used")) later.push("used another AI model");
  if (c.metricsA && c.metricsB) {
    const cost = c.metricsB.cost_usd - c.metricsA.cost_usd;
    if (formatCost(c.metricsA.cost_usd) !== formatCost(c.metricsB.cost_usd)) later.push(`cost ${formatCost(Math.abs(cost))} ${cost > 0 ? "more" : "less"}`);
    const time = c.metricsB.totals.work_s - c.metricsA.totals.work_s;
    if (Math.abs(time) >= Math.max(2, 0.1 * c.metricsA.totals.work_s)) later.push(`was ${formatDuration(Math.abs(time))} ${time > 0 ? "slower" : "faster"}`);
  }
  return `${first}${later.length ? `; the later run ${listWords(later)}` : ""}.`;
}
