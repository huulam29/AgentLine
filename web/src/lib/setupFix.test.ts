import { describe, expect, it } from "vitest";
import type { SetupField } from "../types";
import { canSave, editorFixText, fieldProblems, fixButtonLabel, recheckSummary, saveAfterTest, settingsHref, tabFromHash, valuesToSave } from "./setupFix";

const JIRA: SetupField[] = [
  { name: "JIRA_BASE_URL", label: "Jira site address", secret: false, placeholder: "https://yourteam.atlassian.net" },
  { name: "JIRA_EMAIL", label: "Jira account email", secret: false },
  { name: "JIRA_API_TOKEN", label: "Jira API token", secret: true },
];

describe("setup fix forms", () => {
  it("saves only typed values, trimmed", () => {
    expect(valuesToSave(JIRA, { JIRA_BASE_URL: " https://example.atlassian.net ", JIRA_EMAIL: "  " })).toEqual({
      JIRA_BASE_URL: "https://example.atlassian.net",
    });
  });
  it("catches an address or email that would fail, in plain words", () => {
    const p = fieldProblems(JIRA, { JIRA_BASE_URL: "example.atlassian.net", JIRA_EMAIL: "me" });
    expect(p.JIRA_BASE_URL).toBe("Start the address with https://, like https://yourteam.atlassian.net.");
    expect(p.JIRA_EMAIL).toContain("whole email address");
    expect(fieldProblems(JIRA, { JIRA_BASE_URL: "https://example.atlassian.net", JIRA_EMAIL: "me@example.com" })).toEqual({});
  });
  it("can save once every field is typed and right", () => {
    const all = { JIRA_BASE_URL: "https://example.atlassian.net", JIRA_EMAIL: "me@example.com", JIRA_API_TOKEN: "test-token" };
    expect(canSave(JIRA, all)).toBe(true);
    expect(canSave(JIRA, { ...all, JIRA_API_TOKEN: "" })).toBe(false);
    expect(canSave(JIRA, { ...all, JIRA_BASE_URL: "nope" })).toBe(false);
  });
  it("says Ready, what's left, or that it couldn't check", () => {
    expect(recheckSummary({ status: "ready", issues: [] })).toMatch(/^Ready\./);
    const issue = { node: "a", kind: "key", message: "m", fix: "f" };
    expect(recheckSummary({ status: "needs_setup", issues: [issue, issue] })).toBe("2 things still to set up.");
    expect(recheckSummary(null)).toContain("Couldn't check again");
  });
  it("labels the Fix button by what it does", () => {
    expect(fixButtonLabel({ kind: "secret", title: "Connect Jira", fields: JIRA, test: "jira" })).toBe("Connect Jira");
    expect(fixButtonLabel({ kind: "ai_tool", harness: "claude-code", label: "Claude Code" })).toBe("Add Claude Code");
    expect(fixButtonLabel({ kind: "sign_in", provider: "claude", label: "Claude", command: "claude auth login" })).toBe("Sign in to Claude");
    expect(fixButtonLabel({ kind: "install", harness: "codex", label: "Codex" })).toBe("Install Codex");
    expect(fixButtonLabel({ kind: "check", label: "Start Ollama, then check again" })).toBe("Check again");
    expect(fixButtonLabel(null)).toBe("How to fix");
  });
  it("links to a Settings tab and reads it back", () => {
    expect(settingsHref("mcp")).toBe("#/settings?tab=mcp");
    expect(tabFromHash("#/settings?tab=mcp")).toBe("mcp");
    expect(tabFromHash("#/settings")).toBe(null);
  });
});

describe("fix forms (phase 72)", () => {
  it("asks before saving after a failed connection test", () => {
    expect(saveAfterTest(null)).toEqual({ label: "Save", warning: null });
    expect(saveAfterTest("ok")).toEqual({ label: "Save", warning: null });
    expect(saveAfterTest("failed").label).toBe("Save anyway");
    expect(saveAfterTest("failed").warning).toMatch(/test failed/);
  });
  it("names the value an editor fix asks for", () => {
    expect(editorFixText({ node: "tests", field: "cwd" })).toContain("change cwd");
    expect(editorFixText({ node: "tests" })).toContain('"tests"');
    expect(editorFixText({ node: null })).toMatch(/defaults/);
  });
});
