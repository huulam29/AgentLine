import { describe, expect, it } from "vitest";
import { findStarter, lastRuns, nameProblem, suggestName, takenNames, templateCards, templateTitle } from "./templates";

const T = (name: string, needs: string[] = [], starter = false, description = "Does a thing") => ({ name, needs, starter, description });

describe("templateCards", () => {
  it("puts the starter first, then what needs only a provider", () => {
    const cards = templateCards([
      T("feature-factory", ["Claude Code", "GitHub"], false, "Builds features (needs Claude Code)"),
      T("helpdesk"),
      T("summarize-and-approve", [], true, "Paste some text; an AI summarizes it"),
    ]);
    expect(cards.map((c) => c.name)).toEqual(["summarize-and-approve", "helpdesk", "feature-factory"]);
    expect(cards[0]).toMatchObject({
      title: "Summarize and approve",
      description: "Paste some text; an AI summarizes it.",
      needsLine: "Works with any AI provider",
      starter: true,
      simple: true,
    });
    expect(cards[2].needsLine).toBe("Needs Claude Code and GitHub");
    expect(cards[2].description).toBe("Builds features.");
  });
});

describe("names", () => {
  const pipelines = [
    { name: "summarize-and-approve/pipeline", path: "summarize-and-approve/pipeline.yaml", pipeline: "summarize-and-approve", nodes: 2, issues: 0 },
    { name: "loose", path: "loose.yaml", pipeline: "other", nodes: 1, issues: 0 },
  ];
  it("knows what is taken and suggests a free name", () => {
    const taken = takenNames(pipelines);
    expect(taken.sort()).toEqual(["loose", "other", "summarize-and-approve"]);
    expect(suggestName("summarize-and-approve", taken)).toBe("summarize-and-approve-2");
    expect(suggestName("helpdesk", taken)).toBe("helpdesk");
  });
  it("explains a name it can't use", () => {
    expect(nameProblem("", [])).toBe("Give the pipeline a name.");
    expect(nameProblem("my notes", [])).toMatch(/letters, digits/);
    expect(nameProblem("other", ["other"])).toBe("A pipeline named other already exists.");
    expect(nameProblem("my-notes", ["other"])).toBeNull();
  });
  it("finds the starter pipeline", () => {
    expect(findStarter(pipelines)?.name).toBe("summarize-and-approve/pipeline");
    expect(findStarter([pipelines[1]])).toBeUndefined();
  });
});

describe("lastRuns", () => {
  it("keeps the newest run per pipeline", () => {
    const m = lastRuns([
      { id: "a", flow: "x", status: "done", created_at: 1 },
      { id: "b", flow: "x", status: "dead", created_at: 3 },
      { id: "c", flow: "y", status: "running", created_at: 2 },
    ]);
    expect(m.get("x")?.id).toBe("b");
    expect(m.get("y")?.status).toBe("running");
  });
});

describe("templateTitle", () => {
  it("keeps acronyms upper case", () => {
    expect(templateTitle("ticket-to-eod")).toBe("Ticket to EOD");
    expect(templateTitle("pr-review")).toBe("PR review");
    expect(templateTitle("helpdesk")).toBe("Helpdesk");
  });
});
