import { describe, expect, it } from "vitest";
import { keyFor, mention, moveQuestion, newQuestion, questionProblems, readKeys, readQuestions, toFields, usedBy, writeQuestions } from "./questions";
import type { Model } from "../types";

const model = (start: Model["start"], prompt: string | object = "Read {{payload.text}}"): Model => ({
  name: "p", version: 1, description: null, trigger: null, budget_usd: null, start, edges: [], issues: [],
  nodes: [{ id: "write_it", type: "agent", fields: { type: "agent", prompt } }],
});

describe("a question's key", () => {
  it("comes from the label and is free", () => {
    expect(keyFor("What's the date?", [])).toBe("what_s_the_date");
    expect(keyFor("Tên người nhận", [])).toBe("ten_nguoi_nhan");
    expect(keyFor("2nd name", [])).toBe("q_2nd_name");
    expect(keyFor("Tone", ["tone", "tone_2"])).toBe("tone_3");
    expect(keyFor("Feedback", [])).toBe("feedback_2");
    expect(keyFor("日付", ["question_1"])).toBe("question_2");
  });
  it("stays when the label changes, so steps still find the answer", () => {
    const m = model({ fields: { tone: { label: "Tone", kind: "choice", choices: ["A", "B"], default: "B" } } }, "{{payload.tone}}");
    const qs = readQuestions(m);
    qs[0] = { ...qs[0], label: "How should it sound?" };
    const { fields } = toFields([...qs, newQuestion("Tone")]);
    expect(fields).toEqual({
      tone: { label: "How should it sound?", kind: "choice", choices: ["A", "B"], default: "B" },
      tone_2: { label: "Tone", kind: "text" },
    });
    expect(readQuestions(writeQuestions(m, fields)).map((q) => q.key)).toEqual(["tone", "tone_2"]);
  });
  it("never takes a name a step already reads", () => {
    expect(Object.keys(toFields([newQuestion("Date")], ["date"]).fields)).toEqual(["date_2"]);
  });
});

describe("one box of text", () => {
  it("stays one box while it is the only question", () => {
    const m = model({ input: "text" });
    const [q] = readQuestions(m);
    expect(q).toMatchObject({ key: "text", kind: "long", required: true });
    const { fields } = toFields([{ ...q, label: "Your notes" }]);
    expect(writeQuestions(m, fields).start).toEqual({ input: "text", fields: { text: { label: "Your notes", kind: "long", required: true } } });
  });
  it("becomes a named answer when there are more", () => {
    const m = model({ input: "text" });
    const { fields } = toFields([...readQuestions(m), newQuestion("Who reads it?")]);
    expect(writeQuestions(m, fields).start).toEqual({
      fields: { text: { label: "Input", kind: "long", required: true }, who_reads_it: { label: "Who reads it?", kind: "text" } },
    });
  });
});

describe("a pipeline without its own form", () => {
  it("asks for what the template and the steps have", () => {
    const m = model({ template: { title: "x", tags: [], extra: { a: 1 } } });
    const qs = readQuestions(m);
    expect(qs.map((q) => [q.key, q.kind, q.default])).toEqual([["title", "text", "x"], ["tags", "list", undefined]]);
    expect(writeQuestions(m, toFields(qs).fields).start).toEqual({
      template: { extra: { a: 1 } },
      fields: { title: { label: "Title", kind: "text", default: "x" }, tags: { label: "Tags", kind: "list" } },
    });
    expect(readQuestions(model(null), ["text"]).map((q) => q.key)).toEqual(["text"]);
  });
  it("has no start section when nothing is asked", () => {
    expect(writeQuestions(model({ fields: { a: {} } }), {}).start).toBeNull();
  });
});

describe("what's wrong with the questions", () => {
  it("is said for each", () => {
    const qs = [newQuestion(" "), newQuestion("Tone", "choice"), { ...newQuestion("tone "), kind: "text" as const }, newQuestion("{{x}}")];
    expect([...questionProblems(qs)].map(([i, w]) => [i, w.split(" ")[0]])).toEqual([[0, "Write"], [1, "Give"], [2, "This"], [3, "Leave"]]);
    expect(questionProblems([{ ...newQuestion("Tone", "choice"), choices: ["a", "a ", "b"] }]).size).toBe(0);
  });
  it("drops a first value that no longer fits", () => {
    expect(toFields([{ ...newQuestion("N", "number"), key: "n", default: "three", example: 3 }]).fields).toEqual({ n: { label: "N", kind: "number", example: 3 } });
  });
});

describe("which steps use an answer", () => {
  it("looks in settings and in instruction files", () => {
    const m = model(null, "prompts/a.md");
    expect(usedBy(m, { "prompts/a.md": "{{payload.text_long}}" }, "text")).toEqual([]);
    expect(usedBy(m, { "prompts/a.md": "{{#payload.text?}}" }, "text")).toEqual(["Write it"]);
    m.nodes[0].fields.for_each = "payload.rows";
    expect(usedBy(m, {}, "rows")).toEqual(["Write it"]);
    expect(readKeys(m, { "prompts/a.md": "{{payload.a.b}} {{payload.feedback}}" }).sort()).toEqual(["a", "rows"]);
  });
});

describe("telling the AI about a new question", () => {
  const q = { ...newQuestion("Who reads it?"), key: "who" };
  const long = { ...newQuestion("Notes", "long"), key: "notes" };
  it("goes before how to answer", () => {
    expect(mention("Write.\n\n{{#payload.feedback?}}\nx\n{{/payload.feedback?}}\n## How to answer\nJSON", [q])).toBe(
      "Write.\n\nWho reads it? {{payload.who}}\n\n{{#payload.feedback?}}\nx\n{{/payload.feedback?}}\n## How to answer\nJSON",
    );
  });
  it("goes at the end otherwise", () => {
    expect(mention("Write.", [q, long])).toBe("Write.\n\nWho reads it? {{payload.who}}\n\n## Notes\n<notes>\n{{payload.notes}}\n</notes>\n");
    expect(mention("Write.", [])).toBe("Write.");
  });
});

it("moves a question within the list", () => {
  const qs = [newQuestion("a"), newQuestion("b")];
  expect(moveQuestion(qs, 0, 1).map((q) => q.label)).toEqual(["b", "a"]);
  expect(moveQuestion(qs, 0, -1)).toBe(qs);
});
