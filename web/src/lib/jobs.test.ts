import { describe, expect, it } from "vitest";
import { budgetLine, canCancel, jobLabel, jobStatus } from "./jobs";
import { triageStatus } from "./triage";
import { actionTitle } from "./assistant";

describe("background AI", () => {
  it("names jobs and their statuses", () => {
    expect(jobLabel({ kind: "triage" })).toBe("Finding the cause of a failure");
    expect(jobLabel({ kind: "other" })).toBe("other");
    expect(jobStatus({ status: "queued" })).toEqual({ s: "pending", word: "Waiting" });
    expect(jobStatus({ status: "skipped" }).word).toBe("Skipped");
  });
  it("cancels only unfinished jobs", () => {
    expect(canCancel({ status: "queued" })).toBe(true);
    expect(canCancel({ status: "running" })).toBe(true);
    expect(canCancel({ status: "done" })).toBe(false);
  });
  it("says what the budget is", () => {
    expect(budgetLine({ daily_budget_usd: 0, spent_today_usd: 0 })).toContain("off");
    expect(budgetLine({ daily_budget_usd: 1, spent_today_usd: 0.25 })).toContain("$0.25 of $1.00");
  });
  it("shows a queued triage as queued", () => {
    expect(triageStatus({ status: "running", verdict: null, queued: true }).word).toBe("Waiting to look into it");
    expect(triageStatus({ status: "running", verdict: null }).word).toBe("Looking for the cause");
  });
  it("titles the Chat actions", () => {
    expect(actionTitle({ type: "background", daily_budget_usd: 2, issues: [] })).toContain("$2 a day");
    expect(actionTitle({ type: "background_job", id: "j0123456789ab", issues: [] })).toContain("j0123456789ab");
  });
});
