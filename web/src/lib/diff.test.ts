import { describe, expect, it } from "vitest";
import { diffStats, lineDiff, listDiff, withContext } from "./diff";

describe("lineDiff", () => {
  it("finds changed lines and keeps the rest", () => {
    const d = lineDiff("a\nb\nc\nd", "a\nB\nc\nd\ne");
    expect(d).toEqual([
      { op: " ", text: "a" },
      { op: "-", text: "b" },
      { op: "+", text: "B" },
      { op: " ", text: "c" },
      { op: " ", text: "d" },
      { op: "+", text: "e" },
    ]);
    expect(diffStats(d)).toEqual({ added: 2, removed: 1 });
    expect(lineDiff("same", "same")).toEqual([{ op: " ", text: "same" }]);
  });
  it("collapses unchanged runs", () => {
    const before = Array.from({ length: 20 }, (_, i) => `l${i}`).join("\n");
    const after = before.replace("l10", "X");
    const c = withContext(lineDiff(before, after), 1);
    expect(c[0]).toBeNull();
    expect(c[c.length - 1]).toBeNull();
    expect(c.filter(Boolean).map((l) => l!.text)).toEqual(["l9", "l10", "X", "l11"]);
  });
});

describe("listDiff", () => {
  it("says where each item is on both sides", () => {
    expect(listDiff(["a", "b", "c"], ["a", "c", "d"])).toEqual([
      { op: " ", a: 0, b: 0 },
      { op: "-", a: 1 },
      { op: " ", a: 2, b: 1 },
      { op: "+", b: 2 },
    ]);
    expect(listDiff([], ["x"])).toEqual([{ op: "+", b: 0 }]);
  });
  it("gives up past its limit, and counts only the changed middle", () => {
    expect(listDiff(["a", "b"], ["c", "d"], 3)).toBeNull();
    expect(listDiff(["a", "b", "z"], ["a", "c", "z"], 1)).toHaveLength(4);
  });
});
