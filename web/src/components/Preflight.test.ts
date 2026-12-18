import { describe, expect, it } from "vitest";
import { fixText, needsSetup } from "./Preflight";

describe("preflight helpers", () => {
  it("needs setup only with issues", () => {
    expect(needsSetup(undefined)).toBe(false);
    expect(needsSetup({ status: "ready", issues: [] })).toBe(false);
    const issue = { node: "implement", kind: "harness", message: "m", fix: "Fix: Settings → AI tools", action: { kind: "ai_tool" as const, harness: "claude-code", label: "Claude Code" } };
    expect(needsSetup({ status: "needs_setup", issues: [issue] })).toBe(true);
    expect(fixText(issue)).toBe("Settings → AI tools");
  });
});
