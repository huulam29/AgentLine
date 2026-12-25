// What an action asks for, in plain words (spec 019, src/agentline/actions/catalog.py): the picker's
// groups, and a step's options as a form instead of names and values.
import type { ActionInfo, ActionParam } from "../types";

type Infos = Record<string, ActionInfo> | undefined;

export function actionTitle(infos: Infos, name: string): string {
  return infos?.[name]?.title ?? name;
}

const GROUPS = ["Everyday", "Work apps", "Code", "Other"];

/** The registered actions by group, everyday ones first. */
export function actionGroups(infos: Infos, names: string[]): { group: string; items: { name: string; title: string }[] }[] {
  const by = new Map<string, { name: string; title: string }[]>();
  for (const name of names) {
    const g = infos?.[name]?.group ?? "Other";
    by.set(g, [...(by.get(g) ?? []), { name, title: actionTitle(infos, name) }]);
  }
  const rank = (g: string) => (GROUPS.indexOf(g) + 1 || GROUPS.length + 1);
  return [...by].sort((a, b) => rank(a[0]) - rank(b[0])).map(([group, items]) => ({ group, items }));
}

/** An option as text to edit, or null when it holds something a text box can't show. */
export function paramText(v: unknown): string | null {
  if (v === undefined || v === null) return "";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v) && v.every((x) => typeof x === "string")) return v.join("\n");
  return null;
}

/** The options after picking `to`: what both actions ask for stays, what only the old one knew
 * goes, and the new one's main text starts with what the step reads. */
export function withForAction(infos: Infos, from: string, to: string, value: unknown, reads: string | undefined): Record<string, unknown> | undefined {
  const old = value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
  const next: Record<string, unknown> = {};
  const wants = infos?.[to]?.params ?? null;
  const had = new Set((infos?.[from]?.params ?? []).map((p) => p.name));
  for (const [k, v] of Object.entries(old)) if (!had.has(k) || !wants || wants.some((p) => p.name === k)) next[k] = v;
  for (const p of wants ?? []) if (p.takes === "result" && reads && (next[p.name] ?? "") === "") next[p.name] = `{{${reads}}}`;
  return Object.keys(next).length ? next : undefined;
}

/** Options the form has no field for (typed in the YAML): shown as names and values. */
export function otherOptions(params: ActionParam[], value: Record<string, unknown>): Record<string, unknown> {
  const known = new Set(params.map((p) => p.name));
  return Object.fromEntries(Object.entries(value).filter(([k]) => !known.has(k)));
}
