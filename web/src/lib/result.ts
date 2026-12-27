// A run's outcome for people (phase 56): the result of a finished run, the step a failed run
// stopped at, and the gates waiting for approval. Pure functions over GET /runs/{id}.

import type { Changes, Execution, LineageItem, RunDetail } from "../types";
import { latestByNode } from "./runs";
import { asTable, tableMarkdown } from "./table";
import { fieldLabel, listWords, plainError } from "./words";

export interface ResultSource {
  node: string;
  execution: Execution;
  items: LineageItem[];
}

function outputs(detail: RunDetail, x: Execution): LineageItem[] {
  const attachments = (x.detail.attachments ?? {}) as Record<string, unknown>;
  const lin = detail.lineage.find((l) => l.execution_id === x.id);
  return (lin?.writes ?? []).filter((w) => !(w.name in attachments));
}

/** Actions that hand a result on instead of making one (src/agentline/runtitles.py DELIVERIES). */
const DELIVERIES = new Set(["file.save", "email.send", "chat.send"]);

function isDelivery(n: { type: string | null; fields?: Record<string, unknown> }): boolean {
  return n.type === "action" && DELIVERIES.has(String(n.fields?.uses));
}

/** The finished steps that saved or sent the result, first to last, with what they recorded. */
export function deliveries(detail: RunDetail): { node: string; uses: string; hash: string }[] {
  const nodes = new Map((detail.pipeline?.model?.nodes ?? []).filter(isDelivery).map((n) => [n.id, String(n.fields.uses)]));
  return [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "done" && nodes.has(x.node_id))
    .sort((a, b) => (a.finished_at ?? 0) - (b.finished_at ?? 0))
    .flatMap((x) => outputs(detail, x).slice(0, 1).map((it) => ({ node: x.node_id, uses: nodes.get(x.node_id)!, hash: it.hash })));
}

export interface DeliveryLine {
  text: string;
  /** the saved file, on the engine's computer */
  path?: string;
}

/** What a save or send step did, in a line. */
export function deliveryLine(uses: string, output: unknown): DeliveryLine {
  const o = (output && typeof output === "object" ? output : {}) as Record<string, unknown>;
  if (uses === "file.save") {
    return { text: `Saved as ${String(o.name ?? "a file")}`, ...(typeof o.path === "string" ? { path: o.path } : {}) };
  }
  if (uses === "email.send") {
    const to = Array.isArray(o.to) ? o.to.join(", ") : String(o.to ?? "");
    return { text: to ? `Emailed to ${to}` : "Emailed" };
  }
  return { text: "Sent to your chat app" };
}

/** A result text the AI didn't finish: it reached the step's length limit. One that a person
 * corrected since counts as finished. */
export function wasCut(sources: ResultSource[]): boolean {
  return sources.some((s) =>
    !s.execution.detail.edited &&
    Object.entries(s.execution.detail).some(
      ([k, v]) => k.startsWith("runner_meta.first") && typeof (v as { cut_at?: unknown } | null)?.cut_at === "number" && !s.execution.detail["schema_errors" + k.slice("runner_meta".length)],
    ),
  );
}

/** The outputs that make up a finished run's result: the last steps of the graph (no way on)
 * that wrote something; when none did, the step that finished last with an output. Approval
 * steps and steps that only hand the result on (save, send) don't count while another step wrote
 * something: a run that ends "summarize → approve → save" shows the summary, not the file's size. */
export function resultSources(detail: RunDetail): ResultSource[] {
  const model = detail.pipeline?.model;
  const aside = new Set((model?.nodes ?? []).filter((n) => n.type === "gate" || isDelivery(n)).map((n) => n.id));
  const done = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "done")
    .map((x) => ({ node: x.node_id, execution: x, items: outputs(detail, x) }))
    .filter((s) => s.items.length > 0);
  const content = done.filter((s) => !aside.has(s.node));
  const latest = content.length ? content : done;
  if (!latest.length) return [];
  if (model) {
    const forward = model.edges.filter((e) => e.max_loops == null);
    const leaves = new Set(model.nodes.map((n) => n.id));
    for (const e of forward) leaves.delete(e.src);
    // a step that doesn't count and ends the run passes "last" back to the steps that lead into it
    for (let grew = true; grew; ) {
      grew = false;
      for (const e of forward) {
        if (!aside.has(e.dst) || !leaves.has(e.dst) || leaves.has(e.src)) continue;
        leaves.add(e.src);
        grew = true;
      }
    }
    const ends = latest.filter((s) => leaves.has(s.node));
    if (ends.length) return ends.sort((a, b) => (a.execution.finished_at ?? 0) - (b.execution.finished_at ?? 0));
  }
  return [latest.reduce((a, b) => ((b.execution.finished_at ?? 0) >= (a.execution.finished_at ?? 0) ? b : a))];
}

export interface Failure {
  node: string | null;
  sentence: string;
  technical: string;
}

export interface Rejection {
  node: string | null;
  /** who rejected it, when the engine recorded it */
  by: string | null;
  /** the reason they gave, "" for none */
  comment: string;
}

const REJECTED_BY = /\brejected by ([^:]+?)(?::\s*([\s\S]*))?$/i;

/** Who rejected a gate and why, from the decision the engine recorded: the gate's
 * `detail.rejected_by` / `detail.comment` when present, else its message
 * ("gate approve rejected by ann: too long"). */
export function rejectionOf(x: Pick<Execution, "node_id" | "detail" | "error" | "reason">): Rejection {
  const d = x.detail ?? {};
  const by = typeof d.rejected_by === "string" ? d.rejected_by : typeof d.by === "string" ? d.by : null;
  const comment = typeof d.comment === "string" ? d.comment : null;
  const m = REJECTED_BY.exec(`${x.error ?? x.reason ?? ""}`.trim());
  return { node: x.node_id, by: by ?? m?.[1]?.trim() ?? null, comment: (comment ?? m?.[2] ?? "").trim() };
}

function looksRejected(x: Execution): boolean {
  return x.status === "rejected" || (x.status === "dead" && /\breject/i.test(`${x.reason ?? ""} ${x.error ?? ""}`));
}

/** A run that stopped because a person rejected it (status `rejected`, or an older run that
 * recorded the rejection as a failure): the gate, who and why. Null for any other run. */
export function runRejection(detail: RunDetail): Rejection | null {
  const st = detail.run.status;
  if (st !== "rejected" && st !== "dead") return null;
  const gate = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter(looksRejected)
    .sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0];
  if (gate) return rejectionOf(gate);
  if (st === "rejected") {
    const m = REJECTED_BY.exec(detail.run.error ?? "");
    return { node: null, by: m?.[1]?.trim() ?? null, comment: (m?.[2] ?? "").trim() };
  }
  return null;
}

/** The run's status as shown: an older run that ended "dead" only because a person rejected it
 * shows as rejected too. */
export function shownStatus(detail: RunDetail): string {
  if (detail.run.status === "failed") return detail.run.limit_wait ? "limit-wait" : "retrying";
  return detail.run.status === "dead" && runRejection(detail) ? "rejected" : detail.run.status;
}

/** "Rejected by ann at step approve. The run stopped here. Reason: too long." */
export function rejectionSentence(r: Rejection): string {
  const by = r.by ? ` by ${r.by}` : "";
  const at = r.node ? ` at step ${r.node}` : "";
  const why = r.comment ? ` Reason: ${r.comment}${/[.!?]$/.test(r.comment) ? "" : "."}` : "";
  return `Rejected${by}${at}. The run stopped here.${why}`;
}

/** Why a failed (dead) run stopped, in a sentence, and at which step. A rejection is not a
 * failure: see runRejection. */
export function runFailure(detail: RunDetail): Failure | null {
  if (detail.run.status !== "dead") return null;
  if (runRejection(detail)) return null;
  const dead = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "dead")
    .sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0];
  const technical = dead?.error || detail.run.error || "";
  const sentence = plainError(technical);
  return { node: dead?.node_id ?? null, sentence, technical };
}

export interface WaitingGate {
  node: string;
  execution: Execution;
  prompt: string;
}

/** Gates of this run waiting for a person's decision. */
export function waitingGates(detail: RunDetail): WaitingGate[] {
  const types = new Map((detail.pipeline?.model.nodes ?? []).map((n) => [n.id, n.type]));
  return [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "waiting" && types.get(x.node_id) === "gate")
    .map((x) => ({
      node: x.node_id,
      execution: x,
      prompt: typeof x.detail.prompt === "string" && x.detail.prompt.trim() ? x.detail.prompt : "Approve to continue?",
    }));
}

/** What a waiting gate asks about: the outputs of the steps that lead into it (their latest
 * finished run). Without a graph, the step that finished last with an output. */
export function gateInputs(detail: RunDetail, gate: string): ResultSource[] {
  const latest = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "done" && x.node_id !== gate)
    .map((x) => ({ node: x.node_id, execution: x, items: outputs(detail, x) }))
    .filter((s) => s.items.length > 0);
  const edges = detail.pipeline?.model?.edges ?? [];
  const into = new Set(edges.filter((e) => e.dst === gate).map((e) => e.src));
  const feeding = latest.filter((s) => into.has(s.node));
  if (feeding.length) return feeding;
  if (!latest.length) return [];
  return [latest.reduce((a, b) => ((b.execution.finished_at ?? 0) >= (a.execution.finished_at ?? 0) ? b : a))];
}

/** A value as readable text (Markdown): strings as they are, fields as labelled sections,
 * lists as bullets, lists of flat objects as tables. What Save and (without the marks) Copy give. */
export function valueToText(value: unknown, depth = 0): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  if (typeof value !== "object") return String(value);
  const pad = "  ".repeat(depth);
  if (Array.isArray(value)) {
    const table = asTable(value);
    if (table) return tableMarkdown(table);
    return value
      .map((v) => {
        const t = valueToText(v, depth + 1);
        return `${pad}- ${t.includes("\n") ? t.split("\n").join(`\n${pad}  `) : t}`;
      })
      .join("\n");
  }
  return Object.entries(value as Record<string, unknown>)
    .map(([k, v]) => {
      const t = valueToText(v, 0);
      const simple = v === null || typeof v !== "object";
      if (simple && !t.includes("\n") && t.length <= 80) return `**${fieldLabel(k)}:** ${t}`;
      return depth === 0 ? `## ${fieldLabel(k)}\n\n${t}` : `**${fieldLabel(k)}**\n\n${t}`;
    })
    .join("\n\n");
}

interface Shape {
  properties?: Record<string, Shape>;
  items?: Shape;
}

/** What a step declared about its output (`output_schema` in the pipeline), when it is known. */
export function outputShape(detail: RunDetail, node: string): Shape | undefined {
  const n = detail.pipeline?.model?.nodes.find((x) => x.id === node);
  return n?.fields?.output_schema as Shape | undefined;
}

/** `value` with the fields at every level in the order its step declared, so a table of tasks
 * reads task, owner, due and not due, owner, task. */
export function inDeclaredOrder(value: unknown, shape: Shape | undefined, top = true): unknown {
  if (Array.isArray(value)) return value.map((v) => inDeclaredOrder(v, shape?.items, false));
  if (!value || typeof value !== "object") return value;
  const props = shape && typeof shape === "object" && shape.properties ? shape.properties : {};
  const keys = Object.keys(props);
  const obj = value as Record<string, unknown>;
  const ordered = (top || keys.length ? orderFields(obj, keys) : obj) as Record<string, unknown>;
  return Object.fromEntries(Object.entries(ordered).map(([k, v]) => [k, inDeclaredOrder(v, props[k], false)]));
}

/** Titles for the parts of a result: the output's name in words, with the step's name when two
 * parts would read the same. None for a single part. */
export function partTitles(parts: { node: string; name: string }[]): string[] {
  if (parts.length < 2) return parts.map(() => "");
  const words = parts.map((p) => fieldLabel(p.name));
  return parts.map((p, i) => (words.indexOf(words[i]) === words.lastIndexOf(words[i]) ? words[i] : `${words[i]} (${fieldLabel(p.node)})`));
}

/** `value` with its top-level fields in `order` first (then title/name/summary, then the rest). */
export function orderFields(value: unknown, order: string[]): unknown {
  if (!value || typeof value !== "object" || Array.isArray(value)) return value;
  const obj = value as Record<string, unknown>;
  const lead = [...order, "title", "name", "summary"].filter((k, i, a) => k in obj && a.indexOf(k) === i);
  const out: Record<string, unknown> = {};
  for (const k of lead) out[k] = obj[k];
  for (const k of Object.keys(obj)) if (!(k in out)) out[k] = obj[k];
  return out;
}

/** Whether a run can be tried again with feedback: only a run a person rejected (an older run
 * that recorded the rejection as `dead` can't: the engine refuses it). */
export function canTryAgain(status: string): boolean {
  return status === "rejected";
}

/** What asking for changes repeats and what it keeps, said before it happens; "" when there is
 * nothing to say. `fresh`: the person wants every step done again. */
export function againSentence(c: Changes, fresh = false): string {
  const kept = fresh ? [] : (c.kept ?? []);
  const keeps = kept.length ? `${listWords(kept)} ${kept.length > 1 ? "keep their results" : "keeps its result"}.` : "";
  const acts = c.again.length ? `${kept.length ? "" : "The whole pipeline runs again, with "}${listWords(c.again)}${kept.length ? ` ${c.again.length > 1 ? "run" : "runs"} again` : ""}.` : "";
  return [keeps, acts].filter(Boolean).join(" ");
}

/** The message when Try again is refused: the setup message for a 409 from preflight, else the
 * server's words. */
export function tryAgainError(status: number, body: unknown, message: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (status === 409 && detail && typeof detail === "object" && "message" in detail) {
    return `${String((detail as { message: unknown }).message)} Open the pipeline to set it up.`;
  }
  return message;
}
