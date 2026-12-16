import { describe, expect, it } from "vitest";
import { fieldWord, isAdvancedField, nodeLine, triggerText, withoutTemplates } from "./fieldWords";

describe("graph card lines", () => {
  it("never shows template syntax", () => {
    expect(nodeLine("gate", { prompt: "Approve this summary? {{summarize.summary}}" })).toBe("Approve this summary?");
    expect(nodeLine("gate", { prompt: "{{summarize}}" })).toBe("Waits for your approval");
    expect(nodeLine("gate", { prompt: "Approve:\n{{x.y}}" })).toBe("Approve");
    expect(withoutTemplates("Ship {{a.b}} now?")).toBe("Ship now?");
  });
  it("prefers the step's own description", () => {
    expect(nodeLine("action", { uses: "shell.run", description: "Run the {{x}} tests" })).toBe("Run the tests");
  });
  it("says what an action or wait does", () => {
    expect(nodeLine("action", { uses: "shell.run" })).toBe("Runs a command");
    expect(nodeLine("action", { uses: "custom.thing" })).toBe("custom.thing");
    expect(nodeLine("wait", { for: "github.review" })).toBe("Waits for github review");
    expect(nodeLine("router", { mode: "llm", prompt: "x" })).toBe("The AI picks the way on");
  });
});

describe("field words", () => {
  it("labels fields plainly and keeps the rest under Advanced", () => {
    expect(fieldWord("max_turns").label).toBe("Most AI turns");
    expect(fieldWord("prompt", "gate").label).toBe("Question to approve");
    expect(fieldWord("some_new_field").label).toBe("Some new field");
    expect(isAdvancedField("max_turns")).toBe(true);
    expect(isAdvancedField("prompt")).toBe(false);
    expect(isAdvancedField("max_turns", true)).toBe(false);
  });
  it("says what starts a pipeline", () => {
    expect(triggerText(null)).toBe("Starts when you start a run.");
    expect(triggerText({ type: "schedule", schedule: "0 9 * * 1-5" })).toBe("Runs on a schedule (0 9 * * 1-5).");
    expect(triggerText({ type: "poll", source: "jira" })).toBe("Starts when Jira has new work for you.");
    expect(triggerText({ type: "webhook", source: "github", event: "pull_request" })).toBe(
      "Starts when GitHub sends an event (pull_request).",
    );
  });
});
