// The editor's Steps tab (spec 017): a pipeline as a numbered list in plain words, and the edits
// that keep it a working line of steps. Pure functions on the same Model as the graph.
import type { ActionInfo, Model, ModelNode, NodeType } from "../types";
import { withForAction } from "./actions";
import { addNode, clone, removeNode, setFields } from "./graph";
import { nodeLine, withoutTemplates } from "./fieldWords";
import { routerMode } from "./ai";
import { layout } from "./layout";
import { promptFile } from "./prompts";
import { startInput, startNode } from "./start";
import { nodeTitle } from "./titles";
import { fieldLabel, listWords } from "./words";

export interface Step {
  id: string;
  n: number;
  title: string;
  type: string;
  /** what it does, in full (the graph's card cuts it) */
  line: string;
  /** the ways on, only when it isn't simply "then the next one" */
  ways: string[];
  /** the start of the AI's instructions */
  excerpt: string;
}

const str = (v: unknown) => (typeof v === "string" ? v : "");
const outName = (n: ModelNode) => str(n.fields.out) || n.id;

function reading(model: Model) {
  const ids = model.nodes.map((n) => n.id);
  const { order, backEdges } = layout(ids, model.edges);
  return { ids: order.flat(), backEdges };
}

function describe(n: ModelNode): string {
  const own = withoutTemplates(str(n.fields.description));
  if (own) return own;
  const mode = n.type === "router" ? routerMode(n.fields) : undefined;
  return nodeLine(n.type ?? undefined, mode ? { ...n.fields, mode } : n.fields);
}

/** Prompt text worth showing: not a file name, one paragraph, cut to a line or two. */
function excerpt(n: ModelNode): string {
  const p = str(n.fields.prompt);
  if (n.type !== "agent" && n.type !== "chat") return "";
  if (!p.includes("\n") && /^[\w./-]+\.(md|txt)$/.test(p.trim())) return "";
  const s = withoutTemplates(p);
  return s.length > 160 ? `${s.slice(0, 159).trimEnd()}…` : s;
}

export function stepList(model: Model): Step[] {
  const { ids, backEdges } = reading(model);
  const num = new Map(ids.map((id, i) => [id, i + 1]));
  const byId = new Map(model.nodes.map((n) => [n.id, n]));
  const name = (id: string) => `step ${num.get(id)}, ${nodeTitle(byId.get(id)!)}`;
  return ids.map((id, i) => {
    const node = model.nodes.find((n) => n.id === id)!;
    const out = model.edges.map((e, k) => ({ e, back: backEdges.has(k) })).filter((x) => x.e.src === id && num.has(x.e.dst));
    const plain = out.filter((x) => !x.back && !x.e.when);
    const ways: string[] = [];
    for (const { e, back } of out) {
      if (!back && !e.when) continue;
      const times = e.max_loops != null ? ` (at most ${e.max_loops === 1 ? "once" : `${e.max_loops} times`})` : "";
      const where = back ? `back to ${name(e.dst)}${times}` : `on to ${name(e.dst)}`;
      ways.push(e.when ? `${fieldLabel(e.when.toLowerCase())}: ${where}` : `Goes ${where}`);
    }
    if (plain.length > 1) ways.push(`Then at the same time: ${listWords(plain.map((x) => name(x.e.dst)))}`);
    else if (plain.length === 1 && num.get(plain[0].e.dst) !== i + 2) ways.push(`Then ${name(plain[0].e.dst)}`);
    else if (!out.length && i < ids.length - 1) ways.push("Ends here");
    return { id, n: i + 1, title: nodeTitle(node), type: node.type ?? "?", line: describe(node), ways, excerpt: excerpt(node) };
  });
}

/** One step after another, nothing else: what the Steps tab opens for by default. */
export function isChain(model: Model): boolean {
  if (model.edges.length !== Math.max(0, model.nodes.length - 1)) return false;
  if (model.edges.some((e) => e.when || e.max_loops != null)) return false;
  const src = new Set(model.edges.map((e) => e.src));
  const dst = new Set(model.edges.map((e) => e.dst));
  const known = new Set(model.nodes.map((n) => n.id));
  return (
    src.size === model.edges.length &&
    dst.size === model.edges.length &&
    [...src, ...dst].every((id) => known.has(id)) &&
    reading(model).backEdges.size === 0
  );
}

/** Can a new step go right after this one (null: before the first)? Not where the way on depends
 * on a decision, or several steps follow: those are drawn in the graph. */
export function canInsertAfter(model: Model, after: string | null): boolean {
  if (after === null) {
    const first = reading(model).ids[0];
    return !model.nodes.some((n) => n.type === "chat") && (!model.nodes.length || (isChain(model) && !!first));
  }
  const out = model.edges.filter((e) => e.src === after);
  const node = model.nodes.find((n) => n.id === after);
  return !!node && node.type !== "router" && out.length <= 1 && out.every((e) => !e.when && e.max_loops == null);
}

export type NewStep = Extract<NodeType, "agent" | "gate" | "action">;

const BASE_ID: Record<NewStep, string> = { agent: "new_step", gate: "approval", action: "action" };

const ACTION_ID: Record<string, string> = { "web.read": "read_page", "file.save": "save_file", "email.send": "send_email" };

/** Put a new step after `after` (null: first), wired to read what the step before it made. */
export function insertStep(model: Model, type: NewStep, after: string | null, uses = "", infos?: Record<string, ActionInfo>): { model: Model; id: string } {
  const taken = new Set(model.nodes.map((n) => n.id));
  const base = ACTION_ID[uses] ?? BASE_ID[type];
  let id = base;
  for (let i = 2; taken.has(id); i++) id = `${base}_${i}`;
  const first = reading(model).ids[0];
  const prev = after === null ? undefined : model.nodes.find((n) => n.id === after);
  let m = addNode(model, type, id);
  const out = after === null ? undefined : m.edges.find((e) => e.src === after);
  if (out) {
    out.src = id;
    delete out.chain_index;
  } else if (after === null && first) m.edges.push({ src: id, dst: first });
  if (after !== null) m.edges.push({ src: after, dst: id });
  const source = prev && readable(model, prev);
  const from = source && outName(source);
  const takesText = !prev && startInput(model) === "text";
  // a page's text, not everything known about the page
  const main = source?.type === "action" && infos?.[String(source.fields.uses)]?.gives?.includes("text") ? `${from}.text` : from;
  const reads = main ?? (takesText ? "payload.text" : undefined);
  const shown = reads ? `{{${reads}}}` : "";
  const fields: Record<string, unknown> = { type };
  if (type === "agent") fields.prompt = `Say here what the AI should do${shown ? ` with this:\n\n${shown}` : "."}`;
  else if (type === "gate") fields.prompt = "Is this OK to go on?";
  else {
    fields.uses = uses;
    const options = withForAction(infos, "", uses, undefined, reads);
    if (options) fields.with = options;
  }
  if (from) fields.in = [from];
  m = setFields(m, id, fields);
  if (after === null && m.start?.node === first) m.start = { ...m.start, node: id };
  return { model: m, id };
}

const ONLY_ACTS = new Set(["file.save", "email.send", "chat.send"]);
const saysLittle = (n: ModelNode) => n.type === "gate" || n.type === "wait" || (n.type === "action" && ONLY_ACTS.has(String(n.fields.uses)));

/** The step whose output is worth reading: an approval only says yes, so look before it. */
function readable(model: Model, node: ModelNode): ModelNode {
  let at = node;
  for (let i = 0; i < model.nodes.length && saysLittle(at); i++) {
    const into = model.edges.filter((e) => e.dst === at.id && e.max_loops == null);
    const before = into.length === 1 ? model.nodes.find((n) => n.id === into[0].src) : undefined;
    if (!before) break;
    at = before;
  }
  return at;
}

/** Remove a step and join its neighbours when it stood between two in a simple line. */
export function removeStep(model: Model, id: string): Model {
  const into = model.edges.filter((e) => e.dst === id);
  const out = model.edges.filter((e) => e.src === id);
  const m = removeNode(model, id);
  if (into.length === 1 && out.length === 1 && !out[0].when && out[0].max_loops == null && into[0].src !== out[0].dst) {
    const { chain_index: _gone, ...edge } = into[0];
    void _gone;
    m.edges.push({ ...edge, dst: out[0].dst });
  }
  if (m.start?.node === id) m.start = { ...m.start, node: out[0]?.dst };
  return m;
}

/** What a step reads by name, from `in:` and the `{{...}}` in its texts. */
function reads(node: ModelNode): Set<string> {
  const names = new Set<string>();
  if (Array.isArray(node.fields.in)) for (const x of node.fields.in) names.add(String(x).replace(/\?$/, ""));
  for (const m of JSON.stringify(node.fields).matchAll(/\{\{[#/]?\s*([\w-]+)/g)) names.add(m[1]);
  return names;
}

/** Why a step can't trade places with the one after it, or null when it can. */
export function moveProblem(model: Model, id: string, dir: -1 | 1): string | null {
  if (!isChain(model)) return "Move steps in the Graph tab: this pipeline branches";
  const { ids } = reading(model);
  const i = ids.indexOf(id);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= ids.length) return dir < 0 ? "Already the first step" : "Already the last step";
  const [a, b] = [Math.min(i, j), Math.max(i, j)].map((k) => model.nodes.find((n) => n.id === ids[k])!);
  if (a.type === "chat") return "The chat step always comes first";
  if (reads(b).has(outName(a)) || reads(b).has(a.id)) return `${nodeTitle(b)} uses what ${nodeTitle(a)} makes`;
  if (a.id === startNode(model) && reads(a).has("payload")) return `${nodeTitle(a)} takes the run's input, so it stays first`;
  return null;
}

/** Swap a step with its neighbour in a simple line. */
export function moveStep(model: Model, id: string, dir: -1 | 1): Model {
  if (moveProblem(model, id, dir)) return model;
  const { ids } = reading(model);
  const i = ids.indexOf(id);
  [ids[i], ids[i + dir]] = [ids[i + dir], ids[i]];
  const m = clone(model);
  m.edges = ids.slice(1).map((dst, k) => ({ src: ids[k], dst }));
  if (m.start?.node) m.start = { ...m.start, node: ids[0] };
  return m;
}

/** A copy of a step right after it, reading the same and making its own output. Instructions in a
 * file need a copy of their own: `copyFrom` is that file, for the caller to give it a new name. */
export function duplicateStep(model: Model, id: string): { model: Model; id: string; copyFrom: string | null } | null {
  const node = model.nodes.find((n) => n.id === id);
  if (!node || node.type === "chat" || !canInsertAfter(model, id)) return null;
  const base = id.replace(/_\d+$/, "");
  const names = new Set(model.nodes.flatMap((n) => [n.id, outName(n)]));
  const free = (b: string) => {
    for (let i = 2; ; i++) if (!names.has(`${b}_${i}`)) return `${b}_${i}`;
  };
  const m = clone(model);
  const copy: ModelNode = { id: free(base), type: node.type, fields: clone(node.fields) };
  copy.fields.title = `${nodeTitle(node)} (copy)`.slice(0, 120);
  if (node.fields.out) copy.fields.out = free(outName(node).replace(/_\d+$/, ""));
  m.nodes.push(copy);
  const out = m.edges.find((e) => e.src === id);
  if (out) {
    out.src = copy.id;
    delete out.chain_index;
  }
  m.edges.push({ src: id, dst: copy.id });
  return { model: m, id: copy.id, copyFrom: promptFile(node.fields.prompt) };
}
