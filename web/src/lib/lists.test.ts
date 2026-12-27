import { describe, expect, it } from "vitest";
import type { Approval } from "../api";
import { countsText, estimateText, fileRefusal, grouped, holdsRows, listOfRun, listStatus, nextWaiting, handFiles, handedTimes, onHanded, rowsOfFiles, shownLists, startWords, takeFiles, withColumn, type ListCounts, type ListSummary } from "./lists";

const none: ListCounts = { total: 30, done: 0, working: 0, needs_you: 0, failed: 0, rejected: 0, cancelled: 0, queued: 0, left_out: 0 };
const summary = (o: Partial<ListSummary>): ListSummary => ({
  id: "l1",
  flow: "f",
  title: "June",
  state: "active",
  stopped: false,
  at_once: 3,
  paused_because: null,
  note: null,
  counts: none,
  cost_usd: 0,
  created_by: "me",
  created_at: 0,
  ...o,
});
const ask = (run: string, list?: { id: string; row: number }) =>
  ({ run_id: run, execution_id: `x${run}`, list: list && { ...list, title: "June" } }) as Approval;

describe("a list in words", () => {
  it("counts without the rows left out", () => {
    expect(countsText({ ...none, done: 12, needs_you: 2, failed: 1, left_out: 2 })).toBe("12 of 28 done, 2 need you, 1 failed");
  });
  it("shows a status", () => {
    expect(listStatus(summary({ state: "paused" })).word).toBe("Paused");
    expect(listStatus(summary({ counts: { ...none, needs_you: 3 } })).word).toBe("Waiting for you");
    expect(listStatus(summary({ counts: { ...none, needs_you: 3, queued: 1 } })).word).toBe("In progress");
    expect(listStatus(summary({ state: "done", counts: { ...none, failed: 2 } }))).toEqual({ s: "dead", word: "2 failed" });
  });
  it("says what Start does", () => {
    expect(startWords({ ready: 1, rows: 1 }, 0)).toBe("Start 1 run");
    expect(startWords({ ready: 28, rows: 30 }, 2)).toBe("Start 28 runs without the other 2");
    expect(estimateText(null)).toContain("isn't known yet");
  });
});

describe("one run per file", () => {
  it("knows a file that holds the rows from files that are rows", () => {
    expect(holdsRows([{ name: "June.CSV" }])).toBe(true);
    expect(holdsRows([{ name: "letter.pdf" }])).toBe(false);
    expect(holdsRows([{ name: "a.csv" }, { name: "b.csv" }])).toBe(false);
  });
  it("makes a row of each file", () => {
    expect(rowsOfFiles([{ name: "a.pdf", text: "Dear" }]).rows).toEqual([["File", "Text"], ["a.pdf", "Dear"]]);
  });
  it("says why a file can't be a row", () => {
    expect(fileRefusal("a.txt", " ", [])).toContain("no text");
    expect(fileRefusal("a.txt", "x".repeat(50_001), [])).toContain("too long for a list");
    expect(fileRefusal("a.txt", "x".repeat(50_000), Array(40).fill({ text: "x".repeat(50_000) }))).toContain("second list");
    expect(fileRefusal("a.txt", "x".repeat(50_000), [])).toBeNull();
  });
});

describe("files from Start a run", () => {
  const h = { pipeline: "p", field: "letter", files: [], values: {} };
  it("arrive once, and only for their pipeline", () => {
    handFiles(h);
    expect(takeFiles("p")).toBe(h);
    expect(takeFiles("p")).toBeNull();
    handFiles(h);
    expect(takeFiles("other")).toBeNull();
    expect(takeFiles("p")).toBe(h);
  });
  it("tell a page that is already open", () => {
    const seen: number[] = [];
    const off = onHanded(() => seen.push(handedTimes()));
    handFiles(h);
    off();
    handFiles(h);
    expect(seen).toEqual([handedTimes() - 1]);
    takeFiles("p");
  });
});

describe("matching", () => {
  it("gives a column to one question only", () => {
    expect(withColumn({ a: 0, b: 1 }, "a", 1)).toEqual({ a: 1 });
    expect(withColumn({ a: 0, b: 1 }, "a", null)).toEqual({ b: 1 });
  });
});

describe("one entry per list", () => {
  it("groups approvals by list, rows in order", () => {
    const g = grouped([ask("1"), ask("2", { id: "l", row: 5 }), ask("3"), ask("4", { id: "l", row: 2 })]);
    expect(g.map((x) => (x.kind === "one" ? x.a.run_id : x.all.map((a) => a.run_id)))).toEqual(["1", ["4", "2"], "3"]);
  });
  it("finds the next one that waits, around the end", () => {
    const w = [2, 5, 9].map((row) => ({ row, run_id: `r${row}`, node_id: "n" }));
    expect(nextWaiting(w, 5, "r5")?.row).toBe(9);
    expect(nextWaiting(w, 9, "r9")?.row).toBe(2);
    expect(nextWaiting(w.slice(0, 1), 2, "r2")).toBeNull();
  });
  it("shows open lists first, then recent ones", () => {
    const now = 100 * 86400;
    const l = [
      summary({ id: "new", state: "done", created_at: now - 10 }),
      summary({ id: "old", state: "done", created_at: 0 }),
      summary({ id: "open", created_at: 0 }),
    ];
    expect(shownLists(l, now).map((x) => x.id)).toEqual(["open", "new"]);
  });
  it("reads the list from a run's key", () => {
    expect(listOfRun("list:l_1:4")).toBe("l_1");
    expect(listOfRun("schedule:x:y")).toBeNull();
    expect(listOfRun(null)).toBeNull();
  });
});
