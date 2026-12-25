import { describe, expect, it } from "vitest";
import type { RunDetail } from "../types";
import type { RunMetrics } from "./feedback";
import {
  compareText,
  factRows,
  inOrder,
  pairFields,
  pairInputs,
  pairVersions,
  summarySentence,
  versionAt,
  wordDiff,
  type Compared,
  type Piece,
} from "./compare";

const marked = (ps: Piece[]) => ps.map((p) => (p.only ? `[${p.text}]` : p.text)).join("");

describe("wordDiff", () => {
  it("marks the words only one side has, a phrase as one mark", () => {
    const d = wordDiff("Travel costs go down 20% by Friday.", "Travel costs go up a lot by Friday.");
    expect(marked(d.a)).toBe("Travel costs go [down 20%] by Friday.");
    expect(marked(d.b)).toBe("Travel costs go [up a lot] by Friday.");
    expect(d.rewritten).toBe(false);
  });
  it("keeps every character on both sides", () => {
    const a = "One  two,\n\n- three\tfour";
    const b = "One two\n- 3 four!";
    const d = wordDiff(a, b);
    expect(d.a.map((p) => p.text).join("")).toBe(a);
    expect(d.b.map((p) => p.text).join("")).toBe(b);
  });
  it("doesn't mark a difference in spaces only", () => {
    const d = wordDiff("a b", "a\nb");
    expect([...d.a, ...d.b].some((p) => p.only)).toBe(false);
  });
  it("reads accents as part of a word and Thai or Chinese by character", () => {
    expect(marked(wordDiff("Họp thứ Hai", "Họp thứ Ba").b)).toBe("Họp thứ [Ba]");
    expect(marked(wordDiff("我喜欢茶", "我喜欢水").b)).toBe("我喜欢[水]");
  });
  it("says when a text was written differently throughout", () => {
    const d = wordDiff("The board met on Monday and agreed to cut all travel", "Sales rose because our new shop opened early in spring");
    expect(d.rewritten).toBe(true);
  });
  it("stays quick on long texts, and falls back to lines", () => {
    const text = (seed: number, n: number) => Array.from({ length: n }, (_, i) => `w${(i * seed) % 97}${i % 12 ? " " : "\n"}`).join("");
    const t = performance.now();
    wordDiff(text(3, 1000), text(5, 1000));
    expect(performance.now() - t).toBeLessThan(500);
    const long = wordDiff(`${text(3, 4000)}same line\nold`, `${text(5, 4000)}same line\nnew`);
    expect(long.a.length).toBeGreaterThan(1);
  });
});

describe("compareText", () => {
  it("writes values as a person reads them", () => {
    expect(compareText("**Bold** and `code`")).toBe("Bold and code");
    expect(compareText(["one", "two"])).toBe("• one\n• two");
    expect(compareText([{ task: "Pay", owner: "Ann" }, { task: "Call", owner: "" }])).toBe("• Task: Pay; Owner: Ann\n• Task: Call");
    expect(compareText({ next_step: "Go", empty: "" })).toBe("Next step: Go");
    expect(compareText(true)).toBe("Yes");
  });
});

describe("pairFields", () => {
  it("pairs fields by name and says which side has one", () => {
    const f = pairFields(
      [{ name: "summary", value: { title: "A", points: ["x"], old: "o", none: "" } }],
      [{ name: "summary", value: { title: "A", points: ["y"], extra: "e", none: null } }],
    );
    expect(f.map((x) => [x.label, x.kind])).toEqual([
      ["Title", "same"],
      ["Points", "changed"],
      ["Old", "only-a"],
      ["Extra", "only-b"],
    ]);
  });
  it("names the output when a run has several, and a plain text by what it is", () => {
    const f = pairFields([{ name: "email", value: "Hi" }, { name: "notes", value: { a: "1" } }], [{ name: "email", value: "Hi" }]);
    expect(f.map((x) => x.label)).toEqual(["Email", "Notes: A"]);
    expect(pairFields([{ name: "x", value: "Hi" }], [])[0]).toMatchObject({ label: "Result", kind: "only-a" });
  });
  it("calls the feedback of a second try what it is", () => {
    expect(pairInputs({ text: "t" }, { text: "t", feedback: "shorter" }).map((x) => [x.label, x.kind])).toEqual([
      ["Text", "same"],
      ["Feedback on the earlier try", "only-b"],
    ]);
    expect(pairInputs(null, undefined)).toEqual([]);
  });
});

describe("versions", () => {
  const commits = [
    { commit: "c3", at: 300, message: "edit p" },
    { commit: "c2", at: 200, message: "edit p" },
    { commit: "c1", at: 200, message: "before edit" },
  ];
  it("finds the version a run started with", () => {
    expect(versionAt(commits, 350)).toMatchObject({ commit: "c3", current: true, sure: true });
    expect(versionAt(commits, 250)).toMatchObject({ commit: "c2", current: false, sure: true });
    expect(versionAt(commits, 100)).toMatchObject({ commit: "c1" }); // the files as first found
  });
  it("says nothing when it can't know", () => {
    expect(versionAt([], 100)).toBeNull();
    expect(versionAt([{ commit: "n", at: 200, message: "new p from template x" }], 100)).toBeNull();
  });
  it("isn't sure when files were found changed after that version", () => {
    const found = [{ commit: "c5", at: 500, message: "edit p" }, { commit: "c4", at: 500, message: "before edit" }, ...commits];
    expect(versionAt(found, 400)).toMatchObject({ commit: "c3", sure: false });
  });
  it("puts it in words", () => {
    const [a, b] = [versionAt(commits, 250), versionAt(commits, 350)];
    expect(pairVersions(a, b, true, null).kind).toBe("changed");
    expect(pairVersions(a, b, true, 0).kind).toBe("same"); // restored: nothing differs
    expect(pairVersions(b, b, true, null)).toEqual({ kind: "same", words: "Both used the same version of the pipeline." });
    expect(pairVersions(null, null, true, null).kind).toBe("unknown");
    expect(pairVersions(null, b, false, null).kind).toBe("steps-differ");
  });
});

const run = (id: string, created_at: number, flow = "sum") => ({ run: { id, flow, created_at } }) as unknown as RunDetail;
const metrics = (work_s: number, cost_usd: number, model: string, up = 0, down = 0) =>
  ({
    wall_s: work_s + 60,
    cost_usd,
    totals: { work_s },
    nodes: [{ node: "write", models: [model] }, { node: "approve", models: [] }],
    feedback: { up, down, comments: 0 },
  }) as unknown as RunMetrics;

describe("facts and the sentence", () => {
  const same = { kind: "same" as const, words: "" };
  const base: Compared = {
    a: run("a", 1),
    b: run("b", 2),
    input: pairInputs({ text: "t" }, { text: "t" }),
    result: pairFields([{ name: "s", value: { title: "A", text: "x" } }], [{ name: "s", value: { title: "A", text: "y" } }]),
    metricsA: metrics(20, 0.03, "swift"),
    metricsB: metrics(20.5, 0.03, "swift"),
    version: same,
  };
  it("puts the older run first", () => {
    expect(inOrder(run("b", 2), run("a", 1)).map((x) => x.run.id)).toEqual(["a", "b"]);
  });
  it("lists time, cost, rating and the model of each AI step", () => {
    const rows = factRows(metrics(20, 0.03, "swift", 1), metrics(100, 0.02, "deep", 0, 2));
    expect(rows.map((r) => [r.label, r.a, r.b])).toEqual([
      ["Time the steps worked", "20 s", "1.7 min"],
      ["From start to finish", "80 s", "2.7 min"],
      ["Cost", "$0.03", "$0.02"],
      ["Rating", "Good", "2 x Not good"],
      ["AI model for Write", "swift", "deep"],
    ]);
  });
  it("says what differs in one sentence", () => {
    expect(summarySentence(base)).toBe("The input was the same, but 1 of 2 parts of the result is different.");
    expect(summarySentence({ ...base, result: base.result.slice(0, 1) })).toBe("The input was the same, and the results are the same.");
    expect(
      summarySentence({
        ...base,
        input: pairInputs({ text: "t" }, { text: "t", feedback: "shorter" }),
        metricsB: metrics(8, 0.01, "deep"),
        version: { kind: "changed", words: "" },
      }),
    ).toBe(
      "The later run also got feedback on the earlier try, and 1 of 2 parts of the result is different; the later run used another version of the pipeline, used another AI model, cost $0.02 less and was 12 s faster.",
    );
    expect(summarySentence({ ...base, input: pairInputs({ text: "t" }, { text: "u" }), result: [] })).toBe(
      "The input was different, and neither run has a result.",
    );
    expect(summarySentence({ ...base, b: run("b", 2, "other-one"), metricsA: null, metricsB: null })).toBe(
      "These are runs of different pipelines (Sum and Other one), and 1 of 2 parts of the result is different.",
    );
  });
});
