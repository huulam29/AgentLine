import { describe, expect, it } from "vitest";
import { changedParts, fieldKind, hasBadNumber, itemsFrom, setAt } from "./edits";

describe("editing a value", () => {
  it("changes one place and nothing else", () => {
    const v = { a: "x", rows: [{ who: "Dev" }, { who: "Ann" }] };
    expect(setAt(v, ["rows", 1, "who"], "Zoë")).toEqual({ a: "x", rows: [{ who: "Dev" }, { who: "Zoë" }] });
    expect(v.rows[1].who).toBe("Ann");
    expect(setAt("old", [], "new")).toBe("new");
    expect(Object.keys(setAt({ b: 1, a: 2 }, ["b"], 3) as object)).toEqual(["b", "a"]);
  });
  it("picks a box for each kind", () => {
    expect([fieldKind("a"), fieldKind(1), fieldKind(false), fieldKind(null), fieldKind([]), fieldKind({})]).toEqual(["text", "number", "yes-no", "fixed", "fixed", "fixed"]);
    expect(fieldKind(["a", "b"])).toBe("lines");
    expect(fieldKind(["a\nb"])).toBe("items"); // a line each would tear it apart
    expect(fieldKind([{ a: 1 }])).toBe("items");
    expect(itemsFrom(" a \n\nb")).toEqual(["a", "b"]);
  });
  it("sends only what changed", () => {
    const parts = [{ node: "w", hash: "h1", value: { a: "x" } }, { node: "v", hash: "h2", value: "same" }];
    expect(changedParts(parts, { h1: { a: "y" }, h2: "same" })).toEqual({ w: { value: { a: "y" }, hash: "h1" } });
    expect(changedParts(parts, { h1: { a: "x" } })).toBeUndefined();
    expect(changedParts(parts, {})).toBeUndefined();
  });
  it("finds a number that isn't one", () => {
    expect(hasBadNumber({ a: [1, { b: NaN }] })).toBe(true);
    expect(hasBadNumber({ a: [1, "NaN", null] })).toBe(false);
  });
});
