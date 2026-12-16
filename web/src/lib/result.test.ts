import { describe, expect, it } from "vitest";
import type { Execution, RunDetail } from "../types";
import { orderFields, resultFile, resultSources, runFailure, valueToText, waitingGates } from "./result";

const ex = (node_id: string, status: string, finished_at: number, more: Partial<Execution> = {}): Execution => ({
  id: `${node_id}-x`,
  node_id,
  iteration: 1,
  key: `${node_id}#1`,
  status,
  attempt: 1,
  reclaims: 0,
  cost_usd: 0,
  reason: null,
  error: null,
  detail: {},
  result_ref: null,
  created_at: finished_at,
  started_at: null,
  finished_at,
  ...more,
});

const w = (name: string) => ({ name, hash: `h-${name}`, summary: "", size: 1 });

function detail(executions: Execution[], writes: Record<string, string[]>, status = "done"): RunDetail {
  return {
    run: { id: "r1", flow: "p", status, error: null },
    executions,
    lineage: executions.map((x) => ({
      execution_id: x.id,
      node: x.node_id,
      node_id: x.node_id,
      iteration: 1,
      status: x.status,
      reads: [],
      writes: (writes[x.node_id] ?? []).map(w),
    })),
    pipeline: {
      name: "p",
      model: {
        nodes: [
          { id: "plan", type: "agent" },
          { id: "approve", type: "gate" },
          { id: "write", type: "agent" },
          { id: "notify", type: "action" },
        ],
        edges: [
          { src: "plan", dst: "approve" },
          { src: "approve", dst: "write" },
          { src: "write", dst: "notify" },
          { src: "notify", dst: "plan", max_loops: 2 },
        ],
      },
    },
  } as unknown as RunDetail;
}

describe("resultSources", () => {
  it("takes the last steps of the graph that wrote output", () => {
    const d = detail(
      [ex("plan", "done", 1), ex("write", "done", 2), ex("notify", "done", 3)],
      { plan: ["plan"], write: ["doc"], notify: ["sent"] },
    );
    expect(resultSources(d).map((s) => s.node)).toEqual(["notify"]);
  });

  it("falls back to the step that finished last with an output, skipping attachments", () => {
    const d = detail(
      [
        ex("plan", "done", 1),
        ex("write", "done", 2),
        ex("notify", "done", 3, { detail: { attachments: { transcript: {} } } }),
      ],
      { plan: ["plan"], write: ["doc"], notify: ["transcript"] },
    );
    const s = resultSources(d);
    expect(s.map((x) => x.node)).toEqual(["write"]);
    expect(s[0].items.map((i) => i.name)).toEqual(["doc"]);
  });

  it("shows what was approved, not the approval record, when an approval step ends the run", () => {
    const d = detail([ex("summarize", "done", 1), ex("approve", "done", 2)], {
      summarize: ["summary"],
      approve: ["approve"],
    });
    d.pipeline!.model!.nodes = [
      { id: "summarize", type: "agent" },
      { id: "approve", type: "gate" },
    ] as never;
    d.pipeline!.model!.edges = [{ src: "summarize", dst: "approve" }] as never;
    expect(resultSources(d).map((s) => s.node)).toEqual(["summarize"]);
  });

  it("does not pick a step before an approval in the middle of the pipeline", () => {
    const d = detail(
      [ex("plan", "done", 1), ex("approve", "done", 2), ex("write", "done", 3), ex("notify", "done", 4)],
      { plan: ["plan"], approve: ["approve"], write: ["doc"], notify: ["sent"] },
    );
    expect(resultSources(d).map((s) => s.node)).toEqual(["notify"]);
  });

  it("is empty with no outputs", () => {
    expect(resultSources(detail([ex("plan", "done", 1)], {}))).toEqual([]);
  });
});

describe("runFailure and waitingGates", () => {
  it("names the failed step in a sentence", () => {
    const d = detail([ex("plan", "done", 1), ex("write", "dead", 2, { error: "RuntimeError: model said no\ntrace" })], {}, "dead");
    expect(runFailure(d)).toEqual({ node: "write", sentence: "Model said no.", technical: "RuntimeError: model said no\ntrace" });
    expect(runFailure(detail([], {}, "done"))).toBeNull();
  });

  it("explains a rejection", () => {
    const d = detail([ex("approve", "dead", 2, { reason: "rejected by ann" })], {}, "dead");
    expect(runFailure(d)?.sentence).toBe("It was rejected at this step.");
  });

  it("lists gates waiting with their prompt", () => {
    const d = detail([ex("approve", "waiting", 0, { detail: { prompt: "Ship it?" } }), ex("plan", "waiting", 0)], {}, "waiting");
    const g = waitingGates(d);
    expect(g.map((x) => [x.node, x.prompt])).toEqual([["approve", "Ship it?"]]);
  });
});

describe("valueToText and resultFile", () => {
  it("renders values as readable text", () => {
    expect(valueToText("hello\nworld")).toBe("hello\nworld");
    expect(valueToText({ title: "Fix", next_steps: ["a", "b"] })).toBe("**Title:** Fix\n\n## Next steps\n\n- a\n- b");
    expect(valueToText([{ a: 1 }])).toBe("- **A:** 1");
  });

  it("picks .md for Markdown and .txt otherwise", () => {
    expect(resultFile("p #3", "**x**")).toEqual({ filename: "p-3.md", type: "text/markdown" });
    expect(resultFile("p #3", "plain")).toEqual({ filename: "p-3.txt", type: "text/plain" });
  });
});

describe("orderFields", () => {
  it("puts the declared fields first, then title/summary, then the rest", () => {
    const stored = { actions: ["a"], key_points: ["k"], summary: "s", title: "t" };
    expect(Object.keys(orderFields(stored, ["title", "summary", "key_points", "actions"]) as object)).toEqual([
      "title",
      "summary",
      "key_points",
      "actions",
    ]);
    expect(Object.keys(orderFields(stored, []) as object)).toEqual(["title", "summary", "actions", "key_points"]);
    expect(orderFields("text", ["x"])).toBe("text");
  });
});
