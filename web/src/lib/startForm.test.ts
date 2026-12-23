import { describe, expect, it } from "vitest";
import type { StartInfo } from "../types";
import { emptyLabels, formFields, hasExample, parsePayloadText, payloadFrom, startForm, unanswered, unansweredError, valuesFrom, withExample } from "./startForm";

const template = {
  title: "",
  description: "",
  priority: 2,
  urgent: false,
  labels: ["bug"],
  meta: { team: "web" },
};

describe("formFields", () => {
  it("makes one labelled field per top-level key", () => {
    expect(formFields(template)).toEqual([
      { key: "title", label: "Title", kind: "text" },
      { key: "description", label: "Description", kind: "long" },
      { key: "priority", label: "Priority", kind: "number" },
      { key: "urgent", label: "Urgent", kind: "boolean" },
      { key: "labels", label: "Labels", kind: "list" },
      { key: "meta", label: "Meta", kind: "json" },
    ]);
  });

  it("falls back to the fields the pipeline reads", () => {
    expect(formFields({}, ["payload.task", "payload.repo.url", "task"])).toEqual([
      { key: "task", label: "Task", kind: "text" },
      { key: "repo", label: "Repo", kind: "text" },
    ]);
  });
});

describe("payloadFrom", () => {
  const fields = formFields(template);

  it("builds the JSON for the user and round-trips", () => {
    const values = valuesFrom(fields, template);
    expect(values.labels).toBe("bug");
    expect(values.meta).toBe('{\n  "team": "web"\n}');
    const r = payloadFrom(fields, { ...values, title: "Fix login", labels: "bug\n\n ui " });
    expect(r).toEqual({ payload: { ...template, title: "Fix login", labels: ["bug", "ui"] } });
  });

  it("explains bad numbers and bad JSON fields in plain words", () => {
    const values = valuesFrom(fields, template);
    expect(payloadFrom(fields, { ...values, priority: "high" })).toEqual({
      error: '"Priority" must be a number, like 3 or 2.5.',
    });
    const bad = payloadFrom(fields, { ...values, meta: "{ team: web }" });
    expect("error" in bad && bad.error).toMatch(/^"Meta" isn't valid: a field name must be in double quotes/);
  });

  it("keeps keys that have no field", () => {
    expect(payloadFrom([], {}, { extra: 1 })).toEqual({ payload: { extra: 1 } });
  });

  it("lists empty text fields", () => {
    expect(emptyLabels(fields, valuesFrom(fields, template))).toEqual(["Title", "Description"]);
  });
});

describe("parsePayloadText", () => {
  it("explains mistakes with a place", () => {
    expect(parsePayloadText("{ a: 1 }")).toEqual({
      error: 'The JSON has a mistake: a field name must be in double quotes, like "title" (line 1, column 3).',
    });
    expect(parsePayloadText('{\n  "a": 1,\n}')).toMatchObject({ error: expect.stringContaining("comma before a closing }") });
    expect(parsePayloadText('{"a": 1')).toMatchObject({ error: expect.stringContaining("ends too early") });
    expect(parsePayloadText("[1]")).toMatchObject({ error: expect.stringContaining("curly braces") });
    expect(parsePayloadText("  ")).toEqual({ payload: {} });
    expect(parsePayloadText('{"a": 1}')).toEqual({ payload: { a: 1 } });
  });
});

describe("a pipeline's own form (start.fields)", () => {
  const info: StartInfo = {
    node: "a",
    input: "json",
    template: { extra: "", notes: "", tone: "Formal", urgent: false, names: [] },
    fields: ["notes", "tone", "urgent", "names", "extra"],
    form: [
      { name: "notes", kind: "long", required: true, label: "Your notes", help: "Paste them.", example: "Hi there" },
      { name: "tone", kind: "choice", required: false, choices: ["Friendly", "Formal"], example: "Friendly" },
      { name: "urgent", kind: "yes-no", required: false },
      { name: "names", kind: "list", required: true, example: ["Ana", "Bo"] },
    ],
  };
  const { fields, values, base } = startForm(info);

  it("shows its questions in order, then what else the pipeline reads", () => {
    expect(fields.map((f) => [f.key, f.label, f.kind])).toEqual([
      ["notes", "Your notes", "long"],
      ["tone", "Tone", "choice"],
      ["urgent", "Urgent", "boolean"],
      ["names", "Names", "list"],
      ["extra", "Extra", "text"],
    ]);
    expect(values).toEqual({ notes: "", tone: "Formal", urgent: false, names: "", extra: "" });
  });

  it("names the required questions still open", () => {
    const missing = unanswered(fields, values);
    expect(unansweredError(missing)).toBe('Fill in "Your notes" and "Names" first.');
    expect(unanswered(fields, { ...values, notes: "x", names: "Ana" })).toEqual([]);
    expect(emptyLabels(fields, values)).toEqual(["Extra"]);
  });

  it("fills in the example", () => {
    expect(hasExample(fields)).toBe(true);
    const r = payloadFrom(fields, withExample(fields, values), base);
    expect(r).toEqual({ payload: { extra: "", notes: "Hi there", tone: "Friendly", urgent: false, names: ["Ana", "Bo"] } });
  });

  it("a text pipeline has one box, described or not", () => {
    const text = { node: "a", input: "text" as const, template: null, fields: ["text"] };
    expect(startForm(text).fields).toMatchObject([{ key: "text", label: "Input", kind: "long", required: true }]);
    const own = startForm({ ...text, form: [{ name: "text", kind: "long", required: true, label: "Text to summarize" }] });
    expect(own.fields).toMatchObject([{ key: "text", label: "Text to summarize" }]);
    expect(own.values).toEqual({ text: "" });
  });
});
