import { describe, expect, it } from "vitest";
import { findStarter, lastRuns, nameProblem, needsLine, slugName, suggestName, takenNames, templateCards, templateGroups, templateTitle } from "./templates";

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
    expect(nameProblem("my notes", [])).toMatch(/letters, numbers and dashes/);
    expect(nameProblem("other", ["other"])).toBe("A pipeline named other already exists.");
    expect(nameProblem("my-notes", ["other"])).toBeNull();
  });
  it("turns a typed name into a pipeline name", () => {
    expect(slugName("My nightly tests")).toBe("my-nightly-tests");
    expect(slugName("  Café  report!! v2 ")).toBe("cafe-report-v2");
    expect(slugName("a_b.c")).toBe("a_b.c");
    expect(slugName("!!!")).toBe("");
    expect(nameProblem(slugName("My nightly tests"), [])).toBeNull();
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

describe("live readiness on template cards", () => {
  const t = { name: "ticket-to-eod", description: "", needs: ["Claude Code", "Jira"], starter: false };
  it("says Ready when this computer can run it", () => {
    expect(needsLine({ ...t, ready: true, missing: [] })).toBe("Ready to use");
    expect(templateCards([{ ...t, ready: true, missing: [] }])[0].simple).toBe(true);
  });
  it("names only what is still missing", () => {
    expect(needsLine({ ...t, ready: false, missing: ["Jira"] })).toBe("Needs Jira");
    expect(needsLine({ ...t, ready: false, missing: [] })).toBe("Needs setup");
  });
  it("falls back to the fixed list without a live check", () => {
    expect(needsLine(t)).toBe("Needs Claude Code and Jira");
  });
});

describe("templateGroups", () => {
  const cards = templateCards([
    { ...T("summarize-and-approve", [], true), group: "everyday", give: "Any text", get: "A summary", example: true },
    { ...T("reply-drafter"), group: "everyday", title: "Reply drafter", give: "A message", get: "A reply" },
    { ...T("pr-review", ["GitHub"]), group: "software" },
    T("from-an-older-server"),
  ]);
  it("everyday first, developer templates after", () => {
    expect(templateGroups(cards).map((g) => [g.title, g.cards.map((c) => c.name)])).toEqual([
      ["Everyday", ["summarize-and-approve", "reply-drafter"]],
      ["For software teams", ["from-an-older-server", "pr-review"]],
    ]);
    expect(cards[0].example).toBe(true);
  });
  it("searches every word in the card, and drops empty groups", () => {
    expect(templateGroups(cards, " MESSAGE  reply ").map((g) => g.cards.map((c) => c.title))).toEqual([["Reply drafter"]]);
    expect(templateGroups(cards, "zebra")).toEqual([]);
  });
});
