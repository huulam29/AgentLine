// The run page (phase 90): what leads it, its steps as a plain list, and "Step 2 of 4". Pure
// functions over GET /runs/{id}.
import type { Execution, RunDetail } from "../types";
import { runFailure, shownStatus, waitingGates } from "./result";
import { latestByNode, shownStatusOf } from "./runs";
import { isChain, stepList } from "./steps";
import { nodeTitle, stepTitle } from "./titles";
import { fieldLabel, listWords, statusWord } from "./words";

/** What the page shows first. A run can wait for approval on one branch while another works: the
 * approvals (`waitingGates`) come before whatever this says. */
export type Lead = "result" | "rejected" | "problem" | "cancelled" | "limit" | "chat" | "approval" | "going";

export function runLead(detail: RunDetail): Lead {
  const status = shownStatus(detail);
  if (status === "done") return "result";
  if (status === "rejected") return "rejected";
  if (status === "dead" || status === "needs-review") return "problem";
  if (status === "cancelled") return "cancelled";
  if (status === "limit-wait") return "limit";
  if (waitingGates(detail).length) return "approval";
  const waiting = runSteps(detail).filter((s) => s.status === "waiting");
  if (status === "waiting" && waiting.length && waiting.every((s) => s.type === "chat")) return "chat";
  return "going";
}

export interface RunStep {
  id: string;
  n: number;
  title: string;
  /** what the step does, from the pipeline */
  line: string;
  type: string;
  /** as shown (shownStatusOf), "not-started" before its turn */
  status: string;
  /** the status in words; a step the run never got to says so */
  word: string;
  /** seconds from its start to its end; null while it works or before */
  took: number | null;
  /** the run whose result it kept instead of working (Ask for changes, spec 035) */
  keptFrom: string | null;
  /** when it started, while it works or waits (epoch seconds) */
  since: number | null;
  cost: number;
  /** how often it ran, when a loop came back to it */
  rounds: number;
  /** its latest try */
  latest: Execution | null;
  tasks: { total: number; done: number; failed: number } | null;
}

const ACTIVE = new Set(["running", "ready", "retrying", "limit-wait"]);

export function runSteps(detail: RunDetail): RunStep[] {
  const state = latestByNode(detail.executions);
  const model = detail.pipeline?.model;
  const known = model ? stepList(model) : [];
  const have = new Set(known.map((s) => s.id));
  // steps that ran but aren't in today's pipeline (it was edited, or its file is gone)
  const gone = [...state.keys()]
    .filter((id) => !have.has(id))
    .map((id) => ({ id, title: titleOf(detail, id), line: "", type: "?" }));
  return [...known, ...gone].map((s, i) => {
    const run = state.get(s.id);
    const x = run?.latest ?? null;
    const status = x ? shownStatusOf(x) : "not-started";
    const started = x?.started_at ?? null;
    const counts = detail.node_counts?.[s.id];
    return {
      id: s.id,
      n: i + 1,
      title: s.title,
      line: s.line,
      type: s.type,
      status,
      word: !x && detail.run.terminal ? "Not reached" : statusWord(status, s.type),
      keptFrom: typeof x?.detail?.kept_from === "string" ? x.detail.kept_from : null,
      took: started && x?.finished_at ? Math.max(0, x.finished_at - started) : null,
      since: started && !x?.finished_at && (status === "running" || status === "waiting") ? started : null,
      cost: run ? run.all.reduce((sum, e) => sum + (e.cost_usd || 0), 0) : 0,
      rounds: run?.iterations ?? 0,
      latest: x,
      tasks: counts && counts.total > 1 ? { total: counts.total, done: counts.done, failed: counts.failed } : null,
    };
  });
}

export interface Progress {
  /** "Step 2 of 4: Summarize" */
  title: string;
  /** what it does */
  line: string;
  since: number | null;
  /** nothing works: the run waits for something outside */
  waiting: boolean;
  /** the one step that works, by id */
  step?: string;
}

/** Where a run that hasn't ended is. `why`: what went wrong in the last try, when it's plain. */
export function progress(steps: RunStep[], why?: string | null): Progress {
  const of = (s: RunStep) => `Step ${s.n} of ${steps.length}: ${s.title}`;
  const working = steps.filter((s) => s.status === "running");
  const waiting = steps.filter((s) => s.status === "waiting");
  const now = working.length ? working : waiting.length ? waiting : steps.filter((s) => ACTIVE.has(s.status));
  if (!now.length) return { title: "Getting ready", line: "The first step starts in a moment.", since: null, waiting: false };
  const since = now.map((s) => s.since).filter((t): t is number => t !== null);
  const tasks = now.length === 1 ? now[0].tasks : null;
  if (now.every((s) => s.status === "retrying")) {
    return { title: of(now[0]), line: `${why || "The last try didn't work."} It tries again by itself, up to a minute or two from now.`, since: null, waiting: true };
  }
  return {
    title: now.length === 1 ? of(now[0]) : `${now.length} of ${steps.length} steps at the same time: ${listWords(now.map((s) => s.title))}`,
    line: [now.length === 1 ? now[0].line : "", tasks ? `${tasks.done} of ${tasks.total} parts done.` : ""].filter(Boolean).join(" "),
    since: since.length ? Math.min(...since) : null,
    waiting: !working.length && waiting.length > 0,
    ...(working.length === 1 && now[0].rounds <= 1 ? { step: now[0].id } : {}),
  };
}

/** "Done: 4 of 4 steps" for the steps' heading. */
export function stepsWord(steps: RunStep[]): string {
  const done = steps.filter((s) => s.status === "done").length;
  return `${done} of ${steps.length} done`;
}

export type StepsAs = "steps" | "graph";

/** How the steps show: the person's last choice, else a list for a simple line or on a phone, and
 * the graph where paths branch or a step works on many items. */
export function stepsAs(detail: RunDetail, chosen: string | null, narrow: boolean): StepsAs {
  const model = detail.pipeline?.model;
  if (!model) return "steps";
  if (chosen === "steps" || chosen === "graph") return chosen;
  return narrow || (isChain(model) && !model.nodes.some((n) => n.fields.for_each)) ? "steps" : "graph";
}

export interface Problem {
  /** the step it stopped at */
  step: string | null;
  title: string;
  sentence: string;
  /** what to do about it */
  todo: string;
  technical: string;
  /** where to fix it, when that is known */
  link?: { href: string; label: string };
  /** the AI provider itself failed: asking the Chat would fail too */
  noChat?: boolean;
}

const REASONS: Record<string, [string, string]> = {
  effect_unknown: [
    "It isn't certain whether this step finished what it does outside Agentline, such as sending or publishing something.",
    "Check there first. Try again only if it didn't happen.",
  ],
  loop_exhausted: [
    "The work went back for changes as often as the pipeline allows, and still wasn't accepted.",
    "Look at the last step's result below, then try again or change the instructions.",
  ],
  budget_exceeded: ["It reached the spending limit set in the pipeline.", "Raise the limit in the pipeline, then try again."],
  missing_tools: ["A program this step needs isn't installed.", "Install it, or ask the Chat for help, then try again."],
};

const TRY = "Try the step again, or ask the Chat to find the cause and suggest a fix.";

/** A step's name as this run's pipeline has it. */
function titleOf(detail: RunDetail, id: string): string {
  const node = detail.pipeline?.model.nodes.find((n) => n.id === id);
  return node ? nodeTitle(node) : stepTitle(detail.run.flow, id);
}

/** What went wrong in a failed run, or why a run stopped for a person. */
export function runProblem(detail: RunDetail): Problem | null {
  const at = (id: string | null) => (id ? ` at ${titleOf(detail, id)}` : "");
  const f = runFailure(detail);
  const known = f && detail.failure;
  if (f && known) {
    return {
      step: f.node,
      title: `The run stopped${at(f.node)}`,
      sentence: known.summary,
      todo: known.fix,
      technical: f.technical,
      ...(known.link && known.link_label ? { link: { href: known.link, label: known.link_label } } : {}),
      ...(known.provider ? { noChat: true } : {}),
    };
  }
  if (f) return { step: f.node, title: `The run stopped${at(f.node)}`, sentence: f.sentence, todo: TRY, technical: f.technical };
  if (detail.run.status !== "needs-review") return null;
  const x = [...latestByNode(detail.executions).values()].map((s) => s.latest).find((e) => e.status === "needs-review");
  const [sentence, todo] = REASONS[x?.reason ?? ""] ?? [
    x?.reason ? `${fieldLabel(x.reason)}.` : "It stopped and needs a person to look at it.",
    TRY,
  ];
  return {
    step: x?.node_id ?? null,
    title: `The run needs you${at(x?.node_id ?? null)}`,
    sentence,
    todo,
    technical: [x?.error, x && Object.keys(x.detail).length ? JSON.stringify(x.detail, null, 2) : ""].filter(Boolean).join("\n\n"),
  };
}

/** The input was given again with feedback (Try again): there is an earlier try to compare with. */
export function isSecondTry(detail: RunDetail): boolean {
  const p = detail.run.payload as { feedback?: unknown } | null;
  return !!p && typeof p === "object" && typeof p.feedback === "string" && p.feedback.trim() !== "";
}

/** "1 min 05 s": a time that ticks, so its width stays put. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 60) return `${s} s`;
  const two = (n: number) => String(n).padStart(2, "0");
  if (s < 3600) return `${Math.floor(s / 60)} min ${two(s % 60)} s`;
  return `${Math.floor(s / 3600)} h ${two(Math.floor((s % 3600) / 60))} min`;
}
