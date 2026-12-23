import { describe, expect, it } from "vitest";
import type { RunPage, RunRow } from "../types";
import {
  EMPTY,
  NO_FILTER,
  addPage,
  archiveProblem,
  archivedWords,
  dayGroups,
  deletedWords,
  deleteQuestion,
  emptyWords,
  filterFromHash,
  hashForFilter,
  refreshSize,
  refreshed,
  rowWhen,
  runSubtitle,
  runTitle,
  searchParams,
} from "./runList";

const NOW = new Date(2026, 11, 23, 15, 0).getTime();
const at = (d: number, h = 12) => new Date(2026, 11, d, h).getTime() / 1000;
const row = (id: string, created_at = at(23), more: Partial<RunRow> = {}): RunRow => ({
  id, flow: "summarize-and-approve", number: 1, title: "", named: false, status: "done", error: null,
  terminal: true, cost_usd: 0, created_at, updated_at: created_at, pinned: false, archived: false, ...more,
});
const page = (runs: RunRow[], more: Partial<RunPage> = {}): RunPage => ({
  runs, pinned: [], next_cursor: null, catching_up: false, ...more,
});
const ids = (rows: RunRow[]) => rows.map((r) => r.id).join(" ");

describe("names", () => {
  it("leads with the title, else the pipeline and number", () => {
    const r = row("r1", at(23), { title: "Travel budget", number: 23 });
    expect(runTitle(r)).toBe("Travel budget");
    expect(runSubtitle(r, "yesterday")).toBe("Summarize and approve #23 · yesterday");
    expect(runTitle({ ...r, title: "" })).toBe("Summarize and approve #23");
    expect(runSubtitle({ ...r, title: "" }, "yesterday")).toBe("yesterday");
    expect(runTitle({ flow: null, title: "", number: null })).toBe("A pipeline");
  });
});

describe("filter", () => {
  it("becomes the server's query", () => {
    expect(searchParams(NO_FILTER)).toBe("lists=apart&limit=50"); // a list is one entry
    const q = new URLSearchParams(searchParams({ q: " travel & co ", show: "going", pipeline: "p" }, 80, "1.5~r"));
    expect(Object.fromEntries(q)).toEqual({ q: "travel & co", status: "pending,running,failed", pipeline: "p", cursor: "1.5~r", limit: "80" });
    expect(searchParams({ ...NO_FILTER, show: "archived" })).toBe("archived=true&limit=50");
  });
  it("round-trips through the address, and other addresses carry none", () => {
    const f = { q: "a b", show: "done", pipeline: "" };
    expect(filterFromHash(hashForFilter(f))).toEqual(f);
    expect(filterFromHash("#/runs?show=bogus")).toEqual(NO_FILTER);
    expect(filterFromHash("#/runs")).toBeNull();
    expect(filterFromHash("#/runs/r1")).toBeNull();
  });
  it("says why the list is empty", () => {
    expect(emptyWords(NO_FILTER, false)).toBe("No runs yet.");
    expect(emptyWords({ ...NO_FILTER, q: "x" }, false)).toBe('Nothing matches "x".');
    expect(emptyWords({ ...NO_FILTER, q: "x" }, true)).toContain("still being read");
    expect(emptyWords({ ...NO_FILTER, show: "archived" }, false)).toBe("No archived runs.");
    expect(emptyWords({ ...NO_FILTER, show: "failed" }, false)).toBe("No runs like that.");
  });
});

describe("day groups", () => {
  it("heads Today, Yesterday, then dates", () => {
    const g = dayGroups([row("a"), row("b", at(23, 0)), row("c", at(22, 23)), row("d", at(2)), row("e", at(2, 1))], NOW);
    expect(g.map((x) => [x.label, ids(x.rows)])).toEqual([
      ["Today", "a b"],
      ["Yesterday", "c"],
      [new Date(2026, 11, 2).toLocaleDateString(undefined, { day: "numeric", month: "long" }), "d e"],
    ]);
    expect(dayGroups([row("x", at(23) - 400 * 86400)], NOW)[0].label).toContain("2025");
  });
  it("shows the time under an earlier day, and how long ago elsewhere", () => {
    expect(rowWhen(row("a"), true, NOW)).toBe("3 h ago");
    expect(rowWhen(row("a", at(22, 14)), true, NOW)).toMatch(/2:00|14:00/);
    expect(rowWhen(row("a", at(22, 14)), false, NOW)).toBe("yesterday");
  });
});

describe("paging", () => {
  const [a, b, c, d] = [row("a", 40), row("b", 30), row("c", 20), row("d", 10)];
  it("adds a page without repeating a run", () => {
    const l = addPage({ ...EMPTY, runs: [a, b], next: "x" }, page([b, c], { next_cursor: "y" }));
    expect([ids(l.runs), l.next]).toEqual(["a b c", "y"]);
  });
  it("a refresh replaces what it covers and keeps the older rows", () => {
    const l = { ...EMPTY, runs: [a, b, c, d], next: "end" };
    const fresh = page([row("new", 50), { ...a, status: "dead" }], { next_cursor: "n", pipelines: ["p"] });
    const r = refreshed(l, fresh);
    expect([ids(r.runs), r.next, r.pipelines]).toEqual(["new a b c d", "end", ["p"]]);
    expect(r.runs[1].status).toBe("dead");
    // everything fits in the refresh: nothing old is kept
    expect(ids(refreshed(l, page([a])).runs)).toBe("a");
    // a run pinned since leaves the main list
    expect(ids(refreshed(l, page([a], { next_cursor: "n", pinned: [c] })).runs)).toBe("a b d");
  });
  it("reads back what is shown, within bounds", () => {
    expect(refreshSize(EMPTY)).toBe(50);
    expect(refreshSize({ ...EMPTY, runs: Array(120).fill(a) })).toBe(120);
    expect(refreshSize({ ...EMPTY, runs: Array(900).fill(a) })).toBe(200);
  });
});

describe("archiving", () => {
  it("only ended runs", () => {
    expect(archiveProblem(row("a"))).toBeNull();
    expect(archiveProblem({ terminal: false, status: "waiting" })).toContain("waiting");
    expect(archiveProblem({ terminal: false, status: "running" })).toContain("still going");
  });
  it("says what happened", () => {
    expect(archivedWords(1, [], true)).toBe("Archived. Find it under Archived.");
    expect(archivedWords(3, [], true)).toBe("Archived 3 runs. Find them under Archived.");
    expect(archivedWords(1, [], false)).toBe("Brought back 1 run.");
    expect(archivedWords(0, [{ reason: "Still going." }], true)).toBe("Still going.");
    expect(archivedWords(2, [{ reason: "Still going." }], true)).toContain("1 couldn't be: Still going.");
  });
});

describe("deleting runs", () => {
  it("names the only one, says it is final and what stays", () => {
    expect(deleteQuestion(1, "Travel")).toMatch(/^Delete "Travel" for good\? Its input/);
    expect(deleteQuestion(3, "")).toMatch(/^Delete 3 runs for good\? Their input/);
    expect(deleteQuestion(1, "Travel")).toContain("can't be undone");
    expect(deleteQuestion(1, "Travel")).toContain("backups");
  });
  it("says what happened, also in part", () => {
    expect(deletedWords(1, [])).toBe("Deleted the run for good.");
    expect(deletedWords(2, [{ reason: "It is going." }])).toBe("Deleted 2 runs for good. 1 couldn't be: It is going.");
    expect(deletedWords(0, [{ reason: "It is going." }])).toBe("It is going.");
  });
});
