import { describe, expect, it } from "vitest";
import type { Execution, Model, RunDetail } from "../types";
import { clock, isSecondTry, progress, runLead, runProblem, runSteps, stepsAs, stepsWord } from "./runPage";

const model = (types: Record<string, string>, extra: Partial<Model> = {}): Model => {
  const ids = Object.keys(types);
  return {
    name: "p", version: 1, description: null, trigger: null, budget_usd: null, issues: [],
    nodes: ids.map((id) => ({ id, type: types[id], fields: { type: types[id], description: `Does ${id}` } })),
    edges: ids.slice(1).map((dst, i) => ({ src: ids[i], dst })),
    ...extra,
  };
};
const ex = (node_id: string, status: string, more: Partial<Execution> = {}): Execution => ({
  id: `${node_id}-${more.iteration ?? 1}`, node_id, iteration: 1, key: `${node_id}#1`, status, attempt: 1, reclaims: 0, cost_usd: 0.01,
  reason: null, error: null, detail: {}, result_ref: null, created_at: 1, started_at: 10, finished_at: status === "done" ? 15 : null, ...more,
});
const detail = (status: string, executions: Execution[], m: Model | null = model({ read: "action", write_text: "agent", approve: "gate" }), run = {}) =>
  ({
    run: { id: "r", flow: "p", status, payload: {}, error: null, terminal: ["done", "dead", "rejected", "cancelled"].includes(status), ...run },
    executions, lineage: [], pipeline: m && { name: "p", model: m }, node_counts: {},
  }) as unknown as RunDetail;

describe("runLead", () => {
  it("picks what the page shows first", () => {
    expect(runLead(detail("done", [ex("read", "done")]))).toBe("result");
    expect(runLead(detail("waiting", [ex("approve", "waiting")]))).toBe("approval");
    expect(runLead(detail("dead", [ex("read", "dead")]))).toBe("problem");
    expect(runLead(detail("needs-review", [ex("read", "needs-review")]))).toBe("problem");
    expect(runLead(detail("rejected", [ex("approve", "rejected")]))).toBe("rejected");
    expect(runLead(detail("dead", [ex("approve", "dead", { error: "gate approve rejected by ann" })]))).toBe("rejected");
    expect(runLead(detail("failed", [ex("read", "failed")], undefined, { limit_wait: true }))).toBe("limit");
    expect(runLead(detail("failed", [ex("read", "failed")]))).toBe("going");
    expect(runLead(detail("running", [ex("read", "running")]))).toBe("going");
  });
  it("tells a wait for your reply from a wait for something outside", () => {
    expect(runLead(detail("waiting", [ex("ask", "waiting")], model({ ask: "chat", go: "agent" })))).toBe("chat");
    expect(runLead(detail("waiting", [ex("w", "waiting")], model({ w: "wait" })))).toBe("going");
  });
});

describe("runSteps and progress", () => {
  it("lists every step with its state, time and cost", () => {
    const s = runSteps(detail("running", [ex("read", "done"), ex("write_text", "running", { started_at: 15 })]));
    expect(s.map((x) => [x.n, x.title, x.word, x.took, x.since])).toEqual([
      [1, "Read", "Done", 5, null],
      [2, "Write text", "Running", null, 15],
      [3, "Approve", "Not started", null, null],
    ]);
    expect(progress(s)).toEqual({ title: "Step 2 of 3: Write text", line: "Does write_text", since: 15, waiting: false, step: "write_text" });
    expect(stepsWord(s)).toBe("1 of 3 done");
  });
  it("says that a step is tried again by itself", () => {
    const p = progress(runSteps(detail("failed", [ex("read", "failed")])));
    expect(p).toMatchObject({ title: "Step 1 of 3: Read", waiting: true });
    expect(p.line).toContain("tries again by itself");
    const known = progress(runSteps(detail("failed", [ex("read", "failed")])), "OpenRouter is busy.");
    expect(known.line).toMatch(/^OpenRouter is busy\. It tries again/);
  });
  it("adds up rounds of a loop and says when a step was never reached", () => {
    const s = runSteps(detail("dead", [ex("read", "done"), ex("read", "dead", { iteration: 2 })]));
    expect(s[0]).toMatchObject({ rounds: 2, status: "dead", cost: 0.02 });
    expect(s[2].word).toBe("Not reached");
  });
  it("keeps steps that are no longer in the pipeline, or have no file", () => {
    expect(runSteps(detail("done", [ex("old_step", "done")])).map((x) => x.id)).toEqual(["read", "write_text", "approve", "old_step"]);
    expect(runSteps(detail("done", [ex("old_step", "done")], null)).map((x) => x.title)).toEqual(["Old step"]);
  });
  it("speaks about steps side by side, and about the start", () => {
    const s = runSteps(detail("running", [ex("read", "running"), ex("write_text", "running", { started_at: 8 })]));
    expect(progress(s)).toMatchObject({ title: "2 of 3 steps at the same time: Read and Write text", since: 8 });
    expect(progress(runSteps(detail("pending", []))).title).toBe("Getting ready");
    expect(progress(runSteps(detail("waiting", [ex("read", "waiting")]))).waiting).toBe(true);
  });
  it("counts the parts of a step that works on a list", () => {
    const d = detail("running", [ex("read", "running")]);
    d.node_counts = { read: { total: 5, pending: 2, running: 1, done: 2, failed: 0 } };
    expect(progress(runSteps(d)).line).toBe("Does read 2 of 5 parts done.");
  });
});

describe("stepsAs", () => {
  const line = detail("done", []);
  const branch = detail("done", [], model({ a: "router", b: "agent", c: "agent" }, { edges: [{ src: "a", dst: "b", when: "x" }, { src: "a", dst: "c", when: "y" }] }));
  it("is a list for a line and on a phone, a graph for branches, and what was chosen last", () => {
    expect(stepsAs(line, null, false)).toBe("steps");
    expect(stepsAs(branch, null, false)).toBe("graph");
    expect(stepsAs(branch, null, true)).toBe("steps");
    expect(stepsAs(line, "graph", true)).toBe("graph");
    expect(stepsAs(detail("done", [], null), "graph", false)).toBe("steps"); // nothing to draw
  });
});

describe("runProblem", () => {
  it("says what to do when the AI provider is the problem, and doesn't send you to the Chat", () => {
    const d = detail("dead", [ex("write_text", "dead", { error: "PermanentError: model API 402" })]);
    d.failure = { summary: "No credit left.", fix: "Add credit there.", link: "https://openrouter.ai/x", link_label: "Add credit", provider: "yes" };
    expect(runProblem(d)).toMatchObject({ sentence: "No credit left.", todo: "Add credit there.", link: { label: "Add credit" }, noChat: true });
  });

  it("says where, why and what to do", () => {
    expect(runProblem(detail("dead", [ex("write_text", "dead", { error: "PermanentError: no key" })]))).toMatchObject({
      step: "write_text", title: "The run stopped at Write text", sentence: "No key.", technical: "PermanentError: no key",
    });
    const p = runProblem(detail("needs-review", [ex("read", "needs-review", { reason: "effect_unknown", detail: { key: "k" } })]))!;
    expect(p.title).toBe("The run needs you at Read");
    expect(p.todo).toMatch(/^Check there first/);
    expect(runProblem(detail("needs-review", [ex("read", "needs-review", { reason: "odd_thing" })]))!.sentence).toBe("Odd thing.");
    expect(runProblem(detail("done", []))).toBeNull();
  });
});

describe("small words", () => {
  it("ticks without changing width", () => {
    expect([clock(5.9), clock(65), clock(3725), clock(-3)]).toEqual(["5 s", "1 min 05 s", "1 h 02 min", "0 s"]);
  });
  it("knows a second try by its feedback", () => {
    expect(isSecondTry(detail("done", [], null, { payload: { text: "t", feedback: "shorter" } }))).toBe(true);
    expect(isSecondTry(detail("done", [], null, { payload: "text" }))).toBe(false);
  });
});
