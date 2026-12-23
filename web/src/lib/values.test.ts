import { describe, expect, it } from "vitest";
import type { Model } from "../types";
import { insertValue, valuesFor, withInput } from "./values";
import { fieldName, freeName, readFields, toSchema } from "./answerFields";

const model = (): Model => ({
  name: "p",
  version: 1,
  description: null,
  trigger: null,
  budget_usd: null,
  start: { input: "text" },
  issues: [],
  nodes: [
    {
      id: "summarize",
      type: "agent",
      fields: { out: "summary", output_schema: { type: "object", properties: { title: { type: "string" }, key_points: { type: "array", items: { type: "string" } } } } },
    },
    { id: "approve", type: "gate", fields: {} },
    { id: "translate", type: "agent", fields: { in: ["summary"] } },
    { id: "send", type: "agent", fields: {} },
  ],
  edges: [
    { src: "summarize", dst: "approve" },
    { src: "approve", dst: "translate" },
    { src: "translate", dst: "send" },
    { src: "send", dst: "summarize", when: "again", max_loops: 2 },
  ],
});

describe("values a step can use", () => {
  it("lists earlier steps, nearest first, then the run's input", () => {
    expect(valuesFor(model(), "send")).toEqual([
      { title: "Translate", items: [{ label: "Its answer", path: "translate" }] },
      {
        title: "Summarize",
        items: [
          { label: "Title", path: "summary.title" },
          { label: "Key points", path: "summary.key_points" },
          { label: "Everything", path: "summary" },
        ],
      },
      { title: "The run's input", items: [{ label: "Text", path: "payload.text" }] },
    ]);
  });
  it("gives the first step only the run's input", () => {
    expect(valuesFor(model(), "summarize").map((g) => g.title)).toEqual(["The run's input"]);
  });
  it("finds a JSON input's fields in the start template or in what steps already use", () => {
    const m = { ...model(), start: { template: { ticket: "", team: "" } } };
    expect(valuesFor(m, "summarize")[0].items.map((i) => i.path)).toEqual(["payload.ticket", "payload.team"]);
    const used = { ...model(), start: null };
    used.nodes[0].fields.prompt = "{{payload.url}} {{payload.feedback}}";
    expect(valuesFor(used, "send").at(-1)!.items.map((i) => i.path)).toEqual(["payload.url"]);
  });
  it("puts a value at the cursor, with a space before it when needed", () => {
    expect(insertValue("Use this", 8, 8, "a.b")).toEqual({ text: "Use this {{a.b}}", at: 16 });
    expect(insertValue("Use X now", 4, 5, "a")).toEqual({ text: "Use {{a}} now", at: 9 });
  });
  it("adds the step it comes from to what this step reads, once", () => {
    expect(withInput({}, "summary.title")).toEqual({ in: ["summary"] });
    const f = { in: ["summary?"] };
    expect(withInput(f, "summary.title")).toBe(f);
    expect(withInput(f, "payload.text")).toBe(f);
  });
});

describe("answer fields", () => {
  const schema = {
    type: "object",
    required: ["title"],
    properties: {
      title: { type: "string", description: "Short" },
      points: { type: "array", items: { type: "string" } },
      mood: { type: "string", enum: ["good", "bad"] },
      ok: { type: "boolean" },
      score: { type: "number" },
    },
  };
  it("reads a simple schema and writes the same one back", () => {
    const f = readFields(schema)!;
    expect(f.map((x) => x.kind)).toEqual(["text", "list", "choice", "yesno", "number"]);
    expect(toSchema(f)).toEqual(schema);
  });
  it("leaves anything it can't show in full to JSON", () => {
    for (const s of [
      "schemas/x.json",
      null,
      { type: "array", items: {} },
      { ...schema, additionalProperties: false },
      { type: "object", properties: { a: { type: "integer" } } },
      { type: "object", properties: { a: { type: "string", minLength: 3 } } },
      { type: "object", properties: { a: { type: "array", items: { type: "object" } } } },
      { type: "object", required: ["gone"], properties: {} },
    ])
      expect(readFields(s)).toBeNull();
  });
  it("makes names later steps can use", () => {
    expect(fieldName(" Key points! ")).toBe("key_points");
    expect(fieldName("2nd try")).toBe("f_2nd_try");
    expect(freeName("answer", readFields({ type: "object", properties: { answer: { type: "string" } } })!)).toBe("answer_2");
  });
});
