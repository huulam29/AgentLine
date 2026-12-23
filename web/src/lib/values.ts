// What a step's instructions can use (spec 018): the run's input and what earlier steps made, as
// `{{step.field}}` values a person picks from a list instead of typing.
import type { ActionInfo, Model, ModelNode } from "../types";
import { layout } from "./layout";
import { startInput } from "./start";
import { nodeTitle } from "./titles";
import { fieldLabel } from "./words";

export interface ValueItem {
  /** "Key points" */
  label: string;
  /** "summary.key_points" */
  path: string;
}

export interface ValueGroup {
  /** "Summarize", or "The run's input" */
  title: string;
  items: ValueItem[];
}

const str = (v: unknown) => (typeof v === "string" ? v : "");
export const outName = (n: ModelNode): string => str(n.fields.out) || n.id;

/** The top-level fields an inline output schema declares; none for free text or a schema file. */
export function schemaFields(schema: unknown): string[] {
  const p = (schema as { properties?: unknown } | null | undefined)?.properties;
  return p && typeof p === "object" ? Object.keys(p) : [];
}

function payloadPaths(model: Model): string[] {
  if (startInput(model) !== "json") return ["text"];
  const asked = Object.keys(model.start?.fields ?? {});
  if (asked.length) return [...new Set([...asked, ...Object.keys(model.start?.template ?? {})])];
  const template = model.start?.template;
  if (template && typeof template === "object" && Object.keys(template).length) return Object.keys(template);
  const seen = new Set<string>();
  for (const m of JSON.stringify(model.nodes).matchAll(/\{\{[#/]?\s*payload\.([\w-]+)/g)) if (m[1] !== "feedback") seen.add(m[1]);
  return [...seen];
}

/** Every step that has always finished before `id` starts or may have, nearest last. */
function before(model: Model, id: string): string[] {
  const { order } = layout(model.nodes.map((n) => n.id), model.edges);
  const ahead = new Set<string>();
  const todo = [id];
  while (todo.length) {
    const at = todo.pop()!;
    for (const e of model.edges)
      if (e.dst === at && e.max_loops == null && !ahead.has(e.src) && e.src !== id) {
        ahead.add(e.src);
        todo.push(e.src);
      }
  }
  return order.flat().filter((x) => ahead.has(x));
}

/** The values step `id` can use, grouped by where they come from; the nearest step first. */
export function valuesFor(model: Model, id: string, infos?: Record<string, ActionInfo>): ValueGroup[] {
  const groups: ValueGroup[] = [];
  for (const src of before(model, id).reverse()) {
    const n = model.nodes.find((x) => x.id === src)!;
    if (n.type === "gate" || n.type === "wait" || n.type === "router") continue;
    const name = outName(n);
    const gives = n.type === "action" ? (infos?.[str(n.fields.uses)]?.gives ?? []) : schemaFields(n.fields.output_schema);
    const fields = n.fields.for_each ? [] : gives;
    groups.push({
      title: nodeTitle(n),
      items: fields.length
        ? [...fields.map((f) => ({ label: fieldLabel(f), path: `${name}.${f}` })), { label: "Everything", path: name }]
        : [{ label: "Its answer", path: name }],
    });
  }
  const own = payloadPaths(model);
  if (own.length)
    groups.push({ title: "The run's input", items: own.map((f) => ({ label: model.start?.fields?.[f]?.label || (f === "text" ? "Text" : fieldLabel(f)), path: `payload.${f}` })) });
  return groups;
}

/** Put `{{path}}` where the cursor is; returns the text and the new cursor position. */
export function insertValue(text: string, start: number, end: number, path: string): { text: string; at: number } {
  const v = `{{${path}}}`;
  const head = text.slice(0, start);
  const pad = head && !/\s$/.test(head) ? " " : "";
  return { text: head + pad + v + text.slice(end), at: start + pad.length + v.length };
}

/** A step reads an earlier output by listing it in `in:`; add the one `path` comes from. */
export function withInput(fields: Record<string, unknown>, path: string): Record<string, unknown> {
  const root = path.split(".")[0];
  const now = Array.isArray(fields.in) ? fields.in.map(String) : [];
  if (root === "payload" || now.some((x) => x.replace(/\?$/, "") === root)) return fields;
  return { ...fields, in: [...now, root] };
}
