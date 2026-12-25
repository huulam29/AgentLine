import { describe, expect, it } from "vitest";
import type { Execution, RunDetail } from "../types";
import {
  canTryAgain,
  deliveries,
  deliveryLine,
  tryAgainError,
  gateInputs,
  inDeclaredOrder,
  orderFields,
  partTitles,
  rejectionOf,
  rejectionSentence,
  resultSources,
  runFailure,
  runRejection,
  shownStatus,
  valueToText,
  wasCut,
  waitingGates,
  againSentence,
} from "./result";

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

describe("againSentence", () => {
  it("names what runs again, or says nothing", () => {
    expect(againSentence({ again: [] })).toBe("");
    expect(againSentence({ again: ["Send the email"] })).toBe("The whole pipeline runs again, with Send the email.");
    expect(againSentence({ again: [], kept: ["Read the page"] })).toBe("Read the page keeps its result.");
    expect(againSentence({ again: ["Send"], kept: ["A", "B"] })).toBe("A and B keep their results. Send runs again.");
    expect(againSentence({ again: ["Send"], kept: ["A"] }, true)).toBe("The whole pipeline runs again, with Send.");
    expect(againSentence({ again: ["A", "B", "C"] })).toBe("The whole pipeline runs again, with A, B and C.");
  });
});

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

  it("shows what was saved, not the record of saving it", () => {
    const d = detail([ex("digest", "done", 1), ex("approve", "done", 2), ex("save", "done", 3)], {
      digest: ["digest"],
      approve: ["approve"],
      save: ["save"],
    });
    d.pipeline!.model!.nodes = [
      { id: "digest", type: "agent", fields: {} },
      { id: "approve", type: "gate", fields: {} },
      { id: "save", type: "action", fields: { uses: "file.save" } },
    ];
    d.pipeline!.model!.edges = [
      { src: "digest", dst: "approve" },
      { src: "approve", dst: "save" },
    ];
    expect(resultSources(d).map((s) => s.node)).toEqual(["digest"]);
    expect(deliveries(d)).toEqual([{ node: "save", uses: "file.save", hash: "h-save" }]);
    expect(deliveryLine("file.save", { name: "News.md", path: "/f/News.md" })).toEqual({ text: "Saved as News.md", path: "/f/News.md" });
    expect(deliveryLine("email.send", { sent: true, to: ["a@x.org", "b@x.org"] }).text).toBe("Emailed to a@x.org, b@x.org");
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

  it("treats an older dead-by-rejection run as rejected, not failed", () => {
    const d = detail([ex("approve", "dead", 2, { error: "gate approve rejected by ann: too long" })], {}, "dead");
    expect(runFailure(d)).toBeNull();
    expect(shownStatus(d)).toBe("rejected");
    expect(runRejection(d)).toEqual({ node: "approve", by: "ann", comment: "too long" });
  });

  it("reads a rejected run: who and why", () => {
    const d = detail([ex("plan", "done", 1), ex("approve", "rejected", 2, { error: "gate approve rejected by ann" })], {}, "rejected");
    const r = runRejection(d)!;
    expect(r).toEqual({ node: "approve", by: "ann", comment: "" });
    expect(rejectionSentence(r)).toBe("Rejected by ann at step approve. The run stopped here.");
    expect(rejectionSentence({ node: "approve", by: null, comment: "Too long" })).toBe(
      "Rejected at step approve. The run stopped here. Reason: Too long.",
    );
    expect(runFailure(d)).toBeNull();
    expect(shownStatus(d)).toBe("rejected");
  });

  it("prefers the recorded decision fields", () => {
    expect(rejectionOf({ node_id: "g", detail: { rejected_by: "bo", comment: "no" }, error: null, reason: null })).toEqual({
      node: "g",
      by: "bo",
      comment: "no",
    });
  });

  it("keeps a real failure a failure", () => {
    const d = detail([ex("write", "dead", 2, { error: "boom" })], {}, "dead");
    expect(runRejection(d)).toBeNull();
    expect(shownStatus(d)).toBe("dead");
  });

  it("finds what a gate asks about: the step leading into it", () => {
    const d = detail(
      [ex("plan", "done", 1), ex("write", "done", 3), ex("approve", "waiting", 0)],
      { plan: ["plan"], write: ["draft"] },
      "waiting",
    );
    expect(gateInputs(d, "approve").map((s) => s.node)).toEqual(["plan"]);
    expect(gateInputs(detail([ex("approve", "waiting", 0)], {}, "waiting"), "approve")).toEqual([]);
  });

  it("lists gates waiting with their prompt", () => {
    const d = detail([ex("approve", "waiting", 0, { detail: { prompt: "Ship it?" } }), ex("plan", "waiting", 0)], {}, "waiting");
    const g = waitingGates(d);
    expect(g.map((x) => [x.node, x.prompt])).toEqual([["approve", "Ship it?"]]);
  });
});

describe("valueToText", () => {
  it("renders values as readable text", () => {
    expect(valueToText("hello\nworld")).toBe("hello\nworld");
    expect(valueToText({ title: "Fix", next_steps: ["a", "b"] })).toBe("**Title:** Fix\n\n## Next steps\n\n- a\n- b");
    expect(valueToText([{ a: 1 }])).toBe("- **A:** 1");
  });

  it("renders lists of flat objects as a table", () => {
    expect(valueToText({ tasks: [{ task: "Call", owner: "Ana" }] })).toBe("## Tasks\n\n| Task | Owner |\n| --- | --- |\n| Call | Ana |");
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

describe("try again with feedback (phase 72)", () => {
  it("is offered on rejected runs only", () => {
    expect(canTryAgain("rejected")).toBe(true);
    expect(canTryAgain("dead")).toBe(false);
    expect(canTryAgain("done")).toBe(false);
  });
  it("says what to set up when the start is refused", () => {
    expect(tryAgainError(409, { detail: { message: "x needs setup before it can run." } }, "m")).toBe(
      "x needs setup before it can run. Open the pipeline to set it up.",
    );
    expect(tryAgainError(409, { detail: "run r1 is done, not rejected" }, "run r1 is done")).toBe("run r1 is done");
  });
});

describe("inDeclaredOrder", () => {
  it("orders the fields of nested objects as the step declared them", () => {
    const shape = { properties: { title: {}, tasks: { items: { properties: { task: {}, owner: {}, due: {} } } } } };
    const stored = { tasks: [{ due: "Fri", owner: "Ana", task: "Call" }], title: "t" };
    expect(JSON.stringify(inDeclaredOrder(stored, shape))).toBe('{"title":"t","tasks":[{"task":"Call","owner":"Ana","due":"Fri"}]}');
    expect(inDeclaredOrder([1, "a"], undefined)).toEqual([1, "a"]);
    expect(inDeclaredOrder({ a: null }, { properties: { a: {} } })).toEqual({ a: null });
  });
});

it("partTitles names parts in words", () => {
  expect(partTitles([{ node: "a", name: "x" }])).toEqual([""]);
  expect(partTitles([{ node: "find-problems", name: "review" }, { node: "improve", name: "improved_text" }])).toEqual(["Review", "Improved text"]);
  expect(partTitles([{ node: "a", name: "x" }, { node: "b", name: "x" }])).toEqual(["X (A)", "X (B)"]);
});

describe("an answer that was cut off", () => {
  const source = (detail: Record<string, unknown>) => [{ node: "a", execution: ex("a", "done", 1, { detail }), items: [] }];
  it("is noticed, unless a longer answer replaced it", () => {
    expect(wasCut(source({ "runner_meta.first": { cut_at: 2048 } }))).toBe(true);
    expect(wasCut(source({ "runner_meta.first": { model: "x" } }))).toBe(false);
    expect(wasCut(source({ "runner_meta.first": { cut_at: 2048 }, edited: { by: "me" } }))).toBe(false);
    expect(wasCut(source({ "runner_meta.first": { cut_at: 2048 }, "schema_errors.first": ["x"] }))).toBe(false);
  });
});
