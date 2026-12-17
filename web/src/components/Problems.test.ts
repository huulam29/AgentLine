import { describe, expect, it } from "vitest";
import { issueShown, issueSummary, issueTitle, summaryMarkdown } from "./Problems";

const issue = (n: number, status: string) =>
  ({ number: n, status, title: `t${n}`, source: { kind: "run", ref: `r${n}` }, notes: [], history: [] }) as never;

describe("problems", () => {
  it("filters by issue status", () => {
    expect(issueShown("active", issue(1, "in_progress"))).toBe(true);
    expect(issueShown("active", issue(1, "fixed"))).toBe(false);
    expect(issueShown("closed", issue(1, "wont_fix"))).toBe(true);
    expect(issueShown("all", issue(1, "fixed"))).toBe(true);
  });
  it("writes a markdown summary", () => {
    expect(summaryMarkdown([issue(2, "open")], [])).toContain("- #2 [Open] t2 (run r2)");
  });
});

describe("problems in plain words (phase 72)", () => {
  it("leads with the summary, else the error in plain words", () => {
    expect(issueSummary({ summary: "The key isn't set.", detail: "x#1: KeyError: y" })).toBe("The key isn't set.");
    expect(issueSummary({ detail: "FileNotFoundError: [Errno 2] No such file" })).not.toMatch(/FileNotFoundError/);
    expect(issueSummary({})).toBeNull();
  });
  it("never says dead in an older title", () => {
    expect(issueTitle("Run r01a2809 of my-nightly-tests: dead")).toBe("my-nightly-tests failed");
    expect(issueTitle("Run r1 of x: needs-review")).toBe("x needs your review");
    expect(issueTitle("My flow failed at step a")).toBe("My flow failed at step a");
  });
});
