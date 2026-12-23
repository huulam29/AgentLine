import { describe, expect, it } from "vitest";
import type { IssueRecord } from "../api";
import { problemRows, timesOf } from "./problems";

const issue = (number: number, group: string | undefined, at: number, more: Partial<IssueRecord> = {}): IssueRecord => ({
  number, title: "t", status: "open", source: { kind: "run", ref: `r${number}` }, created_at: at, updated_at: at, last_seen: at, notes: [], history: [], group, ...more,
});

describe("problemRows", () => {
  it("shows the same problem once, led by the latest", () => {
    const rows = problemRows([issue(1, "a", 10), issue(2, "b", 15), issue(3, "a", 20)]);
    expect(rows.map((r) => [r.latest.number, r.all.length])).toEqual([[3, 2], [2, 1]]);
  });
  it("isn't led by an older one that got a note", () => {
    const [row] = problemRows([issue(1, "a", 10, { updated_at: 99 }), issue(2, "a", 20)]);
    expect(row.latest.number).toBe(2);
  });
  it("keeps problems from an older engine apart, and counts retries", () => {
    const rows = problemRows([issue(1, undefined, 10, { occurrences: 3 }), issue(2, undefined, 20)]);
    expect(rows).toHaveLength(2);
    expect(timesOf(rows[1])).toBe(3);
  });
});
