// Plain words for the UI (phase 56): status values and run names as a person reads them.
// Display only: the values sent to and read from the server stay as they are.

import type { Run } from "../types";

const WORDS: Record<string, string> = {
  dead: "Failed",
  failed: "Retrying",
  "limit-wait": "Waiting for usage limit",
  "needs-review": "Needs you",
  done: "Done",
  running: "Running",
  pending: "Not started",
  ready: "Starting",
  waiting: "Waiting",
  skipped: "Skipped",
  cancelled: "Cancelled",
  rejected: "Rejected",
  "not-started": "Not started",
};

/** The word shown for a run or node status. A gate that waits waits for a person's approval;
 * a chat node that waits waits for a reply. */
export function statusWord(status: string | undefined | null, nodeType?: string): string {
  if (!status) return "Not started";
  if (status === "waiting" && nodeType === "gate") return "Waiting for approval";
  if (status === "waiting" && nodeType === "chat") return "Waiting for your reply";
  const w = WORDS[status];
  if (w) return w;
  const s = status.replace(/[-_]+/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Every run's number within its pipeline: 1 for the oldest, counted by creation time
 * (ties by id, so the order is stable). */
export function runNumbers(runs: Pick<Run, "id" | "flow" | "created_at">[]): Map<string, number> {
  const sorted = [...runs].sort((a, b) => a.created_at - b.created_at || a.id.localeCompare(b.id));
  const next = new Map<string, number>();
  const out = new Map<string, number>();
  for (const r of sorted) {
    const n = (next.get(r.flow) ?? 0) + 1;
    next.set(r.flow, n);
    out.set(r.id, n);
  }
  return out;
}

/** "<pipeline> #<n>", or the pipeline alone when the number isn't known yet. */
export function runName(flow: string, n: number | undefined): string {
  return n ? `${flow} #${n}` : flow;
}

/** snake_case / kebab-case / camelCase key as a label: "next_steps" -> "Next steps". */
export function fieldLabel(key: string): string {
  const s = key
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[-_]+/g, " ")
    .trim()
    .toLowerCase();
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : key;
}

/** An engine error as one plain sentence: the first line, without a leading exception class. */
export function plainError(error: string | null | undefined): string {
  const line = (error ?? "")
    .split("\n")
    .map((l) => l.trim())
    .find((l) => l && !/^Traceback/.test(l));
  if (!line) return "Something went wrong.";
  let s = line.replace(/^([A-Za-z_][\w.]*(Error|Exception|Failed|Failure)):\s*/, "");
  if (s.length > 300) s = `${s.slice(0, 297)}…`;
  s = s.charAt(0).toUpperCase() + s.slice(1);
  return /[.!?…]$/.test(s) ? s : `${s}.`;
}

// Plain names for engine terms in labels, titles and buttons (phase 66). Internal names, API
// fields, routes, config keys and test ids keep the engine's words.
export const TERMS = {
  harness: "AI tool",
  harnesses: "AI tools",
  gate: "Approval step",
  payload: "Input",
  defaults: "Default AI",
} as const;

/** The AI tools' names as people know them ("claude-code" -> "Claude Code"); a name the user
 * chose for their own tool shows as it is. */
const HARNESS_TITLES: Record<string, string> = {
  "claude-code": "Claude Code",
  codex: "Codex",
  aider: "Aider",
  opencode: "OpenCode",
  "hermes-agent": "Hermes Agent",
  builtin: "Built-in",
};

export function harnessTitle(name: string | null | undefined): string {
  if (!name) return "";
  return HARNESS_TITLES[name] ?? name;
}

const NODE_KIND_WORDS: Record<string, string> = {
  agent: "Agent",
  action: "Action",
  router: "Router",
  gate: TERMS.gate,
  wait: "Wait",
  chat: "Chat",
};

/** A node type as a person reads it: "gate" -> "Approval step". */
export function nodeKindWord(type: string): string {
  return NODE_KIND_WORDS[type] ?? fieldLabel(type);
}

/** "x" or "x and y" or "x, y and z". */
export function listWords(items: string[]): string {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}
