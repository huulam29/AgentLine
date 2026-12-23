// The template gallery (phase 66, api/templates.py): one card per packaged template, the
// starter first, and the pipeline name a new one gets.

import type { PipelineSummary, Run } from "../types";
import { fieldLabel, listWords } from "./words";

/** GET /api/templates */
export interface TemplateInfo {
  name: string;
  description: string;
  /** what it needs besides a model: "Claude Code", "GitHub", "Jira" */
  needs: string[];
  starter: boolean;
  /** this computer can run it now (the run-start preflight); absent from older servers */
  ready?: boolean | null;
  /** the `needs` still to set up here (plus "an AI provider") */
  missing?: string[];
  /** "everyday" (anyone, with only an AI provider) or "software"; absent from older servers */
  group?: string;
  /** a nicer title than the name gives */
  title?: string | null;
  /** what you put in, and what comes out */
  give?: string;
  get?: string;
  /** its start form has a sample to try it with */
  example?: boolean;
}

export interface TemplateCard {
  name: string;
  title: string;
  description: string;
  /** "Ready to use", "Needs Jira", or (older servers) "Works with any AI provider" */
  needsLine: string;
  /** ready to use here (or, without a live check, needs only an AI provider) */
  simple: boolean;
  starter: boolean;
  group: string;
  give: string;
  get: string;
  example: boolean;
}

/** The gallery's groups, in order. */
const GROUPS = [
  { id: "everyday", title: "Everyday", help: "For anyone. They only need an AI provider." },
  { id: "software", title: "For software teams", help: "For people who work on code. Some need GitHub, Jira or Claude Code." },
];

export interface TemplateGroup {
  id: string;
  title: string;
  help: string;
  cards: TemplateCard[];
}

/** The cards that hold every typed word (title, description, what goes in and out), by group. */
export function templateGroups(cards: TemplateCard[], query = ""): TemplateGroup[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const hit = (c: TemplateCard) => {
    const hay = `${c.title} ${c.name} ${c.description} ${c.give} ${c.get}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  };
  return GROUPS.map((g) => ({ ...g, cards: cards.filter((c) => c.group === g.id && hit(c)) })).filter((g) => g.cards.length);
}

/** The template's own description without the "(needs Claude Code)" the card already says. */
function plainDescription(d: string): string {
  const s = d.replace(/\s*\(needs [^)]*\)\s*$/i, "").trim();
  if (!s) return "";
  const t = s.charAt(0).toUpperCase() + s.slice(1);
  return /[.!?]$/.test(t) ? t : `${t}.`;
}

const ACRONYMS = new Set(["pr", "eod", "ai", "api", "ci", "qa"]);

/** "ticket-to-eod" -> "Ticket to EOD". */
export function templateTitle(name: string): string {
  return fieldLabel(name)
    .split(" ")
    .map((w) => (ACRONYMS.has(w.toLowerCase()) ? w.toUpperCase() : w))
    .join(" ");
}

/** What a template card says about setup: live when the server checked this computer. */
export function needsLine(t: TemplateInfo): string {
  if (t.ready === true) return "Ready to use";
  if (t.ready === false) return t.missing?.length ? `Needs ${listWords(t.missing)}` : "Needs setup";
  return t.needs.length ? `Needs ${listWords(t.needs)}` : "Works with any AI provider";
}

export function templateCards(list: TemplateInfo[]): TemplateCard[] {
  const cards = list.map((t) => ({
    name: t.name,
    title: t.title || templateTitle(t.name),
    description: plainDescription(t.description),
    needsLine: needsLine(t),
    simple: t.ready === true || (t.ready == null && t.needs.length === 0),
    starter: t.starter,
    group: t.group === "everyday" || (t.group === undefined && t.starter) ? "everyday" : "software",
    give: t.give ?? "",
    get: t.get ?? "",
    example: t.example === true,
  }));
  // the starter first, then the ones that need nothing else, then the rest (stable)
  const rank = (c: TemplateCard) => (c.starter ? 0 : c.simple ? 1 : 2);
  return cards.map((c, i) => ({ c, i })).sort((a, b) => rank(a.c) - rank(b.c) || a.i - b.i).map((x) => x.c);
}

const VALID_NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]*$/;

/** A name as typed made into a pipeline name: "My nightly tests" -> "my-nightly-tests".
 * Letters, numbers, "-", "_" and "." stay; anything else becomes one dash. */
export function slugName(typed: string): string {
  return typed
    .trim()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9_.-]+/g, "-")
    .replace(/-{2,}/g, "-")
    .replace(/^[-_.]+|[-_.]+$/g, "");
}

/** Why a pipeline name can't be used, as a sentence; null when it can. */
export function nameProblem(name: string, taken: string[]): string | null {
  const n = name.trim();
  if (!n) return "Give the pipeline a name.";
  if (!VALID_NAME.test(n)) return "Use letters, numbers and dashes, like my-summaries.";
  if (taken.includes(n)) return `A pipeline named ${n} already exists.`;
  return null;
}

/** The names a new pipeline can't take: every pipeline's own name and its folder. */
export function takenNames(pipelines: PipelineSummary[]): string[] {
  const out = new Set<string>();
  for (const p of pipelines) {
    if (p.pipeline) out.add(p.pipeline);
    out.add(p.name.split("/")[0]);
  }
  return [...out];
}

/** The template's name, or name-2, name-3... when that is taken. */
export function suggestName(template: string, taken: string[]): string {
  if (!taken.includes(template)) return template;
  for (let i = 2; ; i++) if (!taken.includes(`${template}-${i}`)) return `${template}-${i}`;
}

/** Each pipeline's newest run, by the pipeline's `name:` (a run's `flow`). */
export function lastRuns(runs: Pick<Run, "id" | "flow" | "status" | "created_at">[]): Map<string, Pick<Run, "id" | "flow" | "status" | "created_at">> {
  const out = new Map<string, Pick<Run, "id" | "flow" | "status" | "created_at">>();
  for (const r of runs) {
    const had = out.get(r.flow);
    if (!had || r.created_at > had.created_at) out.set(r.flow, r);
  }
  return out;
}

/** The starter's pipeline among the user's, if it was created from the starter template. */
export function findStarter(pipelines: PipelineSummary[], starter = "summarize-and-approve"): PipelineSummary | undefined {
  return pipelines.find((p) => p.pipeline === starter) ?? pipelines.find((p) => p.name.split("/")[0] === starter);
}
