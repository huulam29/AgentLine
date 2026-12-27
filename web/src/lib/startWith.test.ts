import { describe, expect, it } from "vitest";
import type { StartInfo } from "../types";
import { payloadFrom, startForm } from "./startForm";
import { answersOf, boxFor, seeded } from "./startWith";

const info = (over: Partial<StartInfo> = {}): StartInfo => ({
  node: "a",
  input: "json",
  template: { tone: "Friendly", say: "", message: "" },
  fields: [],
  form: [
    { name: "tone", kind: "choice", label: "How should it sound?", required: false, choices: ["Friendly", "Formal"] },
    { name: "say", kind: "long", label: "What to say", required: false },
    { name: "message", kind: "long", label: "The message you got", required: true },
  ],
  ...over,
});

describe("run again", () => {
  it("fills in the answers of that run and builds the same input", () => {
    const payload = { tone: "Formal", say: "yes", message: "Hi", ticket: { id: 4 } };
    const s = seeded(info(), { from: "Reply to Helen", pipeline: "p", payload });
    expect(s.values).toEqual({ tone: "Formal", say: "yes", message: "Hi" });
    expect(payloadFrom(startForm(info()).fields, s.values, s.base)).toEqual({ payload });
    expect(s.note).toBe('These are the answers from "Reply to Helen". Change what you like.');
  });

  it("keeps the pipeline's own value for a question added since", () => {
    expect(seeded(info(), { from: "x", payload: { message: "Hi" } }).values).toEqual({ tone: "Friendly", say: "", message: "Hi" });
  });

  it("leaves out what Ask for changes added", () => {
    expect(answersOf({ message: "Hi", feedback: "shorter", last_result: { a: "x" } })).toEqual({ message: "Hi" });
    expect(answersOf("Hi")).toBeNull();
    expect(answersOf([1])).toBeNull();
    expect(answersOf(null)).toBeNull();
  });

  it("fills the one box of a text pipeline, and the first message of a chat", () => {
    const text = seeded(info({ input: "text", template: null, form: undefined }), { from: "x", payload: { text: "Hello" } });
    expect(text.values).toEqual({ text: "Hello" });
    expect(seeded(info({ input: "chat", template: null, form: undefined }), { from: "x", payload: { text: "Hello" } }).message).toBe("Hello");
  });
});

describe("a result in another pipeline", () => {
  it("goes into the required long box, not the first one", () => {
    const s = seeded(info(), { from: "Budget notes", text: "# Result" });
    expect(s.values.message).toBe("# Result");
    expect(s.values.say).toBe("");
    expect(s.note).toBe('The result of "Budget notes" is in "The message you got".');
  });

  it("says so when no box takes a text", () => {
    const s = seeded(info({ template: { count: 2 }, form: undefined }), { from: "x", text: "t" });
    expect(s.ok).toBe(false);
    expect(s.values).toEqual({ count: "2" });
  });

  it("prefers a long box to a short one", () => {
    expect(boxFor([{ key: "a", label: "A", kind: "text", required: true }, { key: "b", label: "B", kind: "long" }])?.key).toBe("b");
    expect(boxFor([{ key: "a", label: "A", kind: "text" }])?.key).toBe("a");
  });
});

describe("the Chat's files", () => {
  it("go into the box, next to the answers the Chat gave", () => {
    const s = seeded(info(), { from: "a.pdf", files: true, text: "Dear", payload: { tone: "Formal", message: "made up" } });
    expect(s.values).toMatchObject({ tone: "Formal", message: "Dear" });
    expect(s.note).toBe('The text of a.pdf is in "The message you got".');
  });
});
