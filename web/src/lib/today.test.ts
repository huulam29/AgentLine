import { describe, expect, it } from "vitest";
import type { Approval } from "../api";
import type { PipelineSummary, RunRow } from "../types";
import type { ListSummary } from "./lists";
import type { ScheduledRow } from "./schedules";
import { comingUp, headline, sortRuns, toStart } from "./today";

const run = (id: string, status: string, more: Partial<RunRow> = {}) => ({ id, status, flow: "p", created_at: 1, ...more }) as RunRow;
const ask = (run_id: string, waiting_since: number) => ({ run_id, waiting_since }) as Approval;

describe("today", () => {
  it("asks for each run once, the longest wait first", () => {
    const t = sortRuns([ask("b", 9), ask("a", 5)], [run("a", "waiting"), run("b", "waiting"), run("c", "needs-review"), run("d", "running"), run("e", "waiting")], []);
    expect(t.asked.map((g) => (g.kind === "one" ? g.a : g.all[0])).map((a) => a.run_id)).toEqual(["a", "b"]);
    expect(t.stuck.map((r) => r.id)).toEqual(["c"]);
    expect(t.going.map((r) => r.id)).toEqual(["d", "e"]);
    expect(headline(t, 2)).toBe("5 things need you");
  });
  it("counts a list once, however many of its answers wait", () => {
    const of = (id: string) => ({ ...ask(id, 1), list: { id: "l", title: "June", row: 1 } }) as Approval;
    const l = (id: string, state: string, counts: object, more = {}) =>
      ({ id, state, counts: { working: 0, queued: 0, needs_you: 0, ...counts }, paused_because: null, ...more }) as unknown as ListSummary;
    const t = sortRuns([of("a"), of("b")], [], [], [
      l("l", "active", { needs_you: 2, queued: 3 }),
      l("p", "paused", { queued: 1 }, { paused_because: "failing" }),
      l("mine", "paused", { queued: 1 }, { paused_because: "person" }),
      l("done", "done", {}),
    ]);
    expect(t.lists.map((x) => x.id)).toEqual(["l"]);
    expect(t.halted.map((x) => x.id)).toEqual(["p"]);
    expect(headline(t, 0)).toBe("2 things need you");
  });
  it("says when there is nothing to do", () => {
    expect(headline(sortRuns([], [run("d", "running")], []), 0)).toBe("One run is in progress");
    expect(headline(sortRuns([], [], []), 0)).toBe("You're all caught up");
  });
  it("mixes schedules by time and leaves paused ones out", () => {
    const row = (name: string, enabled: boolean, next: string[]) => ({ name, enabled, next }) as ScheduledRow;
    const got = comingUp([row("a", true, ["2026-01-02T08:00:00Z", "2026-01-04T08:00:00Z"]), row("b", true, ["2026-01-03T09:00:00+02:00"]), row("c", false, ["2026-01-01T08:00:00Z"])]);
    expect(got.map((g) => g.row.name)).toEqual(["a", "b", "a"]);
  });
  it("offers the pipelines used last first", () => {
    const p = (name: string) => ({ name, pipeline: name }) as PipelineSummary;
    expect(toStart([p("x"), p("y"), p("z")], [run("1", "done", { flow: "z", created_at: 5 }), run("2", "done", { flow: "y", created_at: 3 })], 2).map((x) => x.name)).toEqual(["z", "y"]);
  });
});
