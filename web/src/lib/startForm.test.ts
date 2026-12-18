import { describe, expect, it } from "vitest";
import { emptyLabels, formFields, parsePayloadText, payloadFrom, valuesFrom } from "./startForm";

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
