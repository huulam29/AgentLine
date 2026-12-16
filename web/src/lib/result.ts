// A run's outcome for people (phase 56): the result of a finished run, the step a failed run
// stopped at, and the gates waiting for approval. Pure functions over GET /runs/{id}.

import type { Execution, LineageItem, RunDetail } from "../types";
import { looksLikeMarkdown } from "./markdown";
import { latestByNode } from "./runs";
import { fieldLabel, plainError } from "./words";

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

/** The outputs that make up a finished run's result: the last steps of the graph (no way on)
 * that wrote something; when none did, the step that finished last with an output. Approval
 * steps don't count while another step wrote something: a run that ends "summarize → approve"
 * shows the summary that was approved, not the approval record. */
export function resultSources(detail: RunDetail): ResultSource[] {
  const model = detail.pipeline?.model;
  const gates = new Set((model?.nodes ?? []).filter((n) => n.type === "gate").map((n) => n.id));
  const done = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "done")
    .map((x) => ({ node: x.node_id, execution: x, items: outputs(detail, x) }))
    .filter((s) => s.items.length > 0);
  const content = done.filter((s) => !gates.has(s.node));
  const latest = content.length ? content : done;
  if (!latest.length) return [];
  if (model) {
    const leaves = new Set(model.nodes.map((n) => n.id));
    for (const e of model.edges) if (e.max_loops == null) leaves.delete(e.src);
    // an approval step that ends the run passes "last" back to the steps that lead into it
    for (const e of model.edges) if (e.max_loops == null && gates.has(e.dst) && leaves.has(e.dst)) leaves.add(e.src);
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

/** Why a failed (dead) run stopped, in a sentence, and at which step. */
export function runFailure(detail: RunDetail): Failure | null {
  if (detail.run.status !== "dead") return null;
  const dead = [...latestByNode(detail.executions).values()]
    .map((s) => s.latest)
    .filter((x) => x.status === "dead")
    .sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0];
  const technical = dead?.error || detail.run.error || "";
  const rejected = dead && /reject/i.test(`${dead.reason ?? ""} ${dead.error ?? ""}`);
  const sentence = rejected ? "It was rejected at this step." : plainError(technical);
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

/** A value as readable text (Markdown): strings as they are, fields as labelled sections,
 * lists as bullets. What Copy and Save give. */
export function valueToText(value: unknown, depth = 0): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  if (typeof value !== "object") return String(value);
  const pad = "  ".repeat(depth);
  if (Array.isArray(value)) {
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

/** The file Save writes: Markdown when the text uses it, plain text otherwise. */
export function resultFile(name: string, text: string): { filename: string; type: string } {
  const base = name.replace(/[^\w.-]+/g, "-").replace(/^-+|-+$/g, "") || "result";
  return looksLikeMarkdown(text)
    ? { filename: `${base}.md`, type: "text/markdown" }
    : { filename: `${base}.txt`, type: "text/plain" };
}

/** The field order a step declared (its `output_schema` properties), for showing its output:
 * artifacts are stored as canonical JSON with sorted keys, so the declared order is lost. */
export function schemaOrder(detail: RunDetail, node: string): string[] {
  const n = detail.pipeline?.model?.nodes.find((x) => x.id === node);
  const schema = n?.fields?.output_schema as { properties?: Record<string, unknown> } | undefined;
  return schema?.properties && typeof schema.properties === "object" ? Object.keys(schema.properties) : [];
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
