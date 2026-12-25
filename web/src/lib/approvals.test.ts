import { describe, expect, it } from "vitest";
import { ago, waitingFor, decisionDetail, pipelineTitle, promptHasMore, promptSummary } from "./approvals";
import { decisionToast } from "./live";

describe("approval words", () => {
  it("titles a pipeline", () => {
    expect(pipelineTitle("summarize-and-approve")).toBe("Summarize and approve");
    expect(pipelineTitle(null)).toBe("A pipeline");
  });
  it("summarizes the question in one plain line", () => {
    expect(promptSummary("**Approve** this summary?\n\n## Summary\nlong text")).toBe("Approve this summary?");
    expect(promptSummary("")).toBe("Approve to continue?");
    expect(promptSummary("x".repeat(200)).length).toBe(140);
    expect(promptHasMore("one line")).toBe(false);
    expect(promptHasMore("one\ntwo")).toBe(true);
  });
  it("says when, relative", () => {
    const now = 1_000_000_000_000;
    expect(ago(now / 1000 - 30, now)).toBe("just now");
    expect(ago(now / 1000 - 300, now)).toBe("5 min ago");
    expect(ago(now / 1000 - 7200, now)).toBe("2 h ago");
    expect(ago(null, now)).toBe("");
    expect([30, 300, 7200, 90_000].map((s) => waitingFor(now / 1000 - s, now))).toEqual(["asked just now", "waiting for 5 min", "waiting for 2 h", "waiting since yesterday"]);
    expect(waitingFor(null, now)).toBe("waiting");
  });
  it("says who decided and why", () => {
    expect(decisionDetail({ by: "ann", comment: "too long" })).toBe("by ann: too long");
    expect(decisionDetail({ by: "ann", comment: "" })).toBe("by ann");
  });
  it("confirms a decision", () => {
    expect(decisionToast(false, "Summarize #2", "approve")).toBe("Rejected Summarize #2 at step approve. The run stopped.");
    expect(decisionToast(true, "Summarize #2", undefined, "running")).toBe("Approved Summarize #2. The run goes on.");
    // phase 72: never "goes on" for a run that already ended
    expect(decisionToast(true, "Summarize #2", "approve", "done")).toBe("Approved Summarize #2 at step approve. The run is done.");
    expect(decisionToast(true, "Summarize #2")).toBe("Approved Summarize #2.");
    expect(decisionToast(true, "Summarize #2", undefined, "dead")).not.toMatch(/goes on/);
  });
});
