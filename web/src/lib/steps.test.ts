import { describe, expect, it } from "vitest";
import type { ActionInfo, Model, ModelEdge, ModelNode } from "../types";
import { canInsertAfter, insertStep, isChain, moveProblem, moveStep, removeStep, stepList } from "./steps";

const node = (id: string, type: string, fields: Record<string, unknown> = {}): ModelNode => ({ id, type, fields: { type, ...fields } });
const model = (nodes: ModelNode[], edges: ModelEdge[], more: Partial<Model> = {}): Model => ({
  name: "p", version: 1, description: null, trigger: null, budget_usd: null, nodes, edges, issues: [], ...more,
});
const line = () =>
  model(
    [
      node("summarize", "agent", { out: "summary", prompt: "Summarize {{payload.text}}", description: "Writes a short summary" }),
      node("approve", "gate", { in: ["summary"], prompt: "OK? {{summary.title}}" }),
    ],
    [{ src: "summarize", dst: "approve", chain_index: 0 }],
    { start: { input: "text" } },
  );
const path = (m: Model) => m.edges.map((e) => `${e.src}>${e.dst}`).sort();

describe("everyday actions", () => {
  const infos: Record<string, ActionInfo> = {
    "web.read": { title: "Read a web page", group: "Everyday", gives: ["title", "text"], params: [] },
    "file.save": {
      title: "Save a file",
      group: "Everyday",
      params: [{ name: "content", label: "What to save", kind: "long", required: true, takes: "result" }],
    },
  };
  it("saves what the step before the approval made", () => {
    const { model: m, id } = insertStep(line(), "action", "approve", "file.save", infos);
    expect(id).toBe("save_file");
    const saved = m.nodes.find((n) => n.id === id)!;
    expect(saved.fields).toEqual({ type: "action", uses: "file.save", with: { content: "{{summary}}" }, in: ["summary"] });
    // a step after it reads the summary too: a saved file has nothing to say
    const next = insertStep(m, "agent", id, "", infos).model.nodes.at(-1)!;
    expect(next.fields.in).toEqual(["summary"]);
  });
  it("reads a page's text, not all that is known about it", () => {
    const read = insertStep(model([], []), "action", null, "web.read", infos).model;
    const next = insertStep(read, "agent", "read_page", "", infos).model.nodes.at(-1)!;
    expect(next.fields.prompt).toContain("{{read_page.text}}");
    expect(next.fields.in).toEqual(["read_page"]);
  });
});

describe("stepList", () => {
  it("numbers a simple line and says nothing about the way on", () => {
    const s = stepList(line());
    expect(s.map((x) => [x.n, x.title, x.line, x.ways])).toEqual([
      [1, "Summarize", "Writes a short summary", []],
      [2, "Approve", "Waits for your approval", []],
    ]);
    expect(s[0].excerpt).toBe("Summarize");
  });
  it("says in words where decisions and loops go", () => {
    const m = model(
      [node("build", "agent"), node("check", "router", { switch: "build.state" }), node("ship", "gate"), node("tell", "action")],
      [
        { src: "build", dst: "check" },
        { src: "check", dst: "build", when: "CHANGES", max_loops: 2 },
        { src: "check", dst: "ship", when: "ok" },
        { src: "check", dst: "tell", when: "no" },
      ],
    );
    const s = stepList(m);
    expect(s.map((x) => x.id).slice(0, 2)).toEqual(["build", "check"]);
    expect(s[1].ways[0]).toBe("Changes: back to step 1, Build (at most 2 times)");
    expect(s[1].ways[1]).toMatch(/^Ok: on to step [34], Ship$/);
    expect(isChain(m)).toBe(false);
    expect(canInsertAfter(m, "check")).toBe(false);
  });
  it("names steps that run at the same time", () => {
    const m = model([node("a", "agent"), node("b", "agent"), node("c", "agent")], [{ src: "a", dst: "b" }, { src: "a", dst: "c" }]);
    expect(stepList(m)[0].ways).toEqual(["Then at the same time: step 2, B and step 3, C"]);
  });
  it("shows no file name as instructions", () => {
    expect(stepList(model([node("a", "agent", { prompt: "prompts/a.md" })], []))[0].excerpt).toBe("");
  });
});

describe("insertStep", () => {
  it("goes between two steps and reads the one before", () => {
    const { model: m, id } = insertStep(line(), "agent", "summarize");
    expect(path(m)).toEqual(["new_step>approve", "summarize>new_step"]);
    expect(m.nodes.find((n) => n.id === id)!.fields).toMatchObject({ in: ["summary"], prompt: expect.stringContaining("{{summary}}") });
    expect(isChain(m)).toBe(true);
  });
  it("after an approval reads what was approved, and picks a free name", () => {
    const a = insertStep(line(), "agent", "approve");
    expect(a.model.nodes.at(-1)!.fields.in).toEqual(["summary"]);
    expect(insertStep(a.model, "agent", a.id).id).toBe("new_step_2");
  });
  it("before the first step takes the run's text", () => {
    const { model: m, id } = insertStep(line(), "agent", null);
    expect(path(m)).toContain(`${id}>summarize`);
    expect(m.nodes.at(-1)!.fields.prompt).toContain("{{payload.text}}");
  });
  it("starts an empty pipeline", () => {
    expect(insertStep(model([], []), "gate", null).model.edges).toEqual([]);
  });
});

describe("removeStep", () => {
  it("joins the neighbours", () => {
    const { model: m, id } = insertStep(line(), "gate", "summarize");
    expect(path(removeStep(m, id))).toEqual(["summarize>approve"]);
    expect(path(removeStep(line(), "approve"))).toEqual([]);
  });
});

describe("moveStep", () => {
  it("says why a step has to stay", () => {
    expect(moveProblem(line(), "approve", -1)).toBe("Approve uses what Summarize makes");
    expect(moveProblem(line(), "approve", 1)).toBe("Already the last step");
    expect(moveStep(line(), "approve", -1)).toEqual(line());
  });
  it("swaps two independent steps", () => {
    const m = model([node("a", "gate"), node("b", "gate"), node("c", "gate")], [{ src: "a", dst: "b" }, { src: "b", dst: "c" }]);
    expect(path(moveStep(m, "c", -1))).toEqual(["a>c", "c>b"]);
  });
});
