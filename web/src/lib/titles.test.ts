import { afterEach, expect, it } from "vitest";
import type { Model } from "../types";
import { renameNode } from "./graph";
import { duplicateStep, stepList } from "./steps";
import { nodeTitle, pipelineTitle, rememberTitles, stepTitle } from "./titles";

afterEach(() => rememberTitles([]));

const line = (): Model => ({
  name: "p", version: 1, description: null, trigger: null, budget_usd: null, issues: [], start: { node: "write" },
  nodes: [
    { id: "write", type: "agent", fields: { type: "agent", prompt: "prompts/write.md", title: "Write the update" } },
    { id: "ok", type: "gate", fields: { type: "gate", in: ["write"], prompt: "{{write.text}}" } },
  ],
  edges: [{ src: "write", dst: "ok", chain_index: 0 }],
});

it("shows the title a pipeline or step was given, else its name in words", () => {
  rememberTitles([{ name: "a/pipeline", path: "", pipeline: "a", title: "週報", step_titles: { s_1: "Read" }, nodes: 1, issues: 0 }]);
  expect([pipelineTitle("a"), pipelineTitle("a/pipeline"), pipelineTitle("weekly-update"), pipelineTitle(null)]).toEqual(["週報", "週報", "Weekly update", "A pipeline"]);
  expect([stepTitle("a", "s_1"), stepTitle("a", "s_2"), stepTitle(null, "s_1")]).toEqual(["Read", "S 2", "S 1"]);
  expect(nodeTitle(line().nodes[1])).toBe("Ok");
  expect(stepList(line())[0].title).toBe("Write the update");
});

it("renaming an id keeps what refers to it", () => {
  const m = renameNode(line(), "write", "draft");
  expect(m.nodes[0]).toMatchObject({ id: "draft", prev_id: "write", fields: { out: "write" } });
  expect(m.start?.node).toBe("draft");
  expect(renameNode(line(), "ok", "yes").nodes[1].fields.out).toBeUndefined();
});

it("copies a step right after it", () => {
  const r = duplicateStep(line(), "write")!;
  expect(r).toMatchObject({ id: "write_2", copyFrom: "prompts/write.md" });
  expect(r.model.edges).toEqual([{ src: "write_2", dst: "ok" }, { src: "write", dst: "write_2" }]);
  expect(nodeTitle(r.model.nodes[2])).toBe("Write the update (copy)");
  const again = duplicateStep(r.model, "write_2")!;
  expect(again.id).toBe("write_3");
});
