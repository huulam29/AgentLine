// Run view helpers: latest execution per node and the graph colored by status.

import type { Execution, LineageEntry, RunDetail } from "../types";
import type { FlowNode } from "./graph";

export interface NodeRunState {
  latest: Execution;
  iterations: number;
  all: Execution[];
}

/** Latest iteration (then latest attempt row) per node. */
export function latestByNode(executions: Execution[]): Map<string, NodeRunState> {
  const out = new Map<string, NodeRunState>();
  for (const x of executions) {
    const cur = out.get(x.node_id);
    if (!cur) {
      out.set(x.node_id, { latest: x, iterations: x.iteration, all: [x] });
      continue;
    }
    cur.all.push(x);
    cur.iterations = Math.max(cur.iterations, x.iteration);
    if (
      x.iteration > cur.latest.iteration ||
      (x.iteration === cur.latest.iteration && x.created_at >= cur.latest.created_at)
    ) {
      cur.latest = x;
    }
  }
  return out;
}

const REJECTED = /\bgate \S+ rejected by\b/i;

/** A status as shown: an execution or run that ended "dead" only because a person rejected a
 * gate (recorded that way before the engine had a `rejected` status) shows as rejected. */
export function shownStatusOf(x: { status: string; error?: string | null; reason?: string | null; limit_wait?: boolean }): string {
  if (x.status === "failed") return x.limit_wait ? "limit-wait" : "retrying"; // between two tries, not over
  return x.status === "dead" && REJECTED.test(`${x.error ?? ""} ${x.reason ?? ""}`) ? "rejected" : x.status;
}

export function withRunState(nodes: FlowNode[], detail: RunDetail): FlowNode[] {
  const state = latestByNode(detail.executions);
  return nodes.map((n) => {
    const s = state.get(n.id);
    return {
      ...n,
      data: {
        ...n.data,
        issues: [],
        status: s ? shownStatusOf(s.latest) : "not-started",
        iterations: s?.iterations ?? 0,
        tasks: detail.node_counts?.[n.id],
      },
    };
  });
}

export function lineageFor(detail: RunDetail, executionId: string): LineageEntry | undefined {
  return detail.lineage.find((l) => l.execution_id === executionId);
}

export const TERMINAL = new Set(["done", "dead", "cancelled", "rejected"]);

export function formatCost(usd: number | null | undefined): string {
  if (usd == null) return "–";
  return usd < 0.01 && usd > 0 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
}

export function formatTime(ts: number | null | undefined): string {
  if (!ts) return "–";
  return new Date(ts * 1000).toLocaleString();
}

/** The status tone (decision 59): pass (done, mint), run (running, cyan), attn (a person must
 * act: needs-review, or a gate waiting; amber), fail (failed / dead, red), wait (pending, ready,
 * waiting on something else; steel), skip (skipped / cancelled; dimmed), stop (rejected: a person
 * said no; a normal outcome, neutral, not a failure). Unknown statuses are "wait". */
export type ColorGroup = "pass" | "fail" | "run" | "attn" | "wait" | "skip" | "stop";

export function colorGroup(status: string | undefined, nodeType?: string): ColorGroup {
  switch (status) {
    case "done":
      return "pass";
    case "failed":
    case "dead":
      return "fail";
    case "needs-review":
      return "attn";
    case "waiting":
      return nodeType === "gate" || nodeType === "chat" ? "attn" : "wait"; // waits for you
    case "running":
      return "run";
    case "skipped":
    case "cancelled":
      return "skip";
    case "rejected":
      return "stop";
    default:
      return "wait"; // pending, ready, not-started
  }
}

/** Toolbar dashboard: nodes per color group and tasks running / total across the run. */
export function runSummary(detail: RunDetail): {
  nodes: Record<ColorGroup, number>;
  tasksRunning: number;
  tasksTotal: number;
  tasksFailed: number;
} {
  const nodes: Record<ColorGroup, number> = { pass: 0, fail: 0, run: 0, attn: 0, wait: 0, skip: 0, stop: 0 };
  for (const s of latestByNode(detail.executions).values()) nodes[colorGroup(shownStatusOf(s.latest))] += 1;
  let tasksRunning = 0;
  let tasksTotal = 0;
  let tasksFailed = 0;
  for (const c of Object.values(detail.node_counts ?? {})) {
    tasksRunning += c.running;
    tasksTotal += c.total;
    tasksFailed += c.failed;
  }
  return { nodes, tasksRunning, tasksTotal, tasksFailed };
}

/** Can the user retry this node now? (its latest execution is dead or needs-review) */
export function canRetry(status: string | undefined): boolean {
  return status === "dead" || status === "needs-review";
}

/** How long the run view waits before reading its run again: every 2 s while it runs, every 10 s
 * after it ended, so a retry or new attempt made elsewhere (Chat, CLI, a chat app) still shows
 * (phase 72). */
export function pollDelay(status: string, updatedAt = 0): number {
  if (Math.abs(Date.now() / 1000 - updatedAt) < 6) return 2_000; // its automatic name comes just after it ends
  return TERMINAL.has(status) ? 10_000 : 2_000;
}
