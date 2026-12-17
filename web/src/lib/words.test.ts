import { describe, expect, it } from "vitest";
import { fieldLabel, harnessTitle, plainError, runName, runNumbers, statusWord } from "./words";

describe("statusWord", () => {
  it("names a usage-limit wait", () => {
    expect(statusWord("limit-wait")).toBe("Waiting for usage limit");
  });
  it("uses plain words", () => {
    expect(statusWord("dead")).toBe("Failed");
    expect(statusWord("needs-review")).toBe("Needs you");
    expect(statusWord("waiting", "gate")).toBe("Waiting for approval");
    expect(statusWord("waiting")).toBe("Waiting");
    expect(statusWord("done")).toBe("Done");
    expect(statusWord(undefined)).toBe("Not started");
    expect(statusWord("some-new_state")).toBe("Some new state");
    expect(statusWord("rejected")).toBe("Rejected");
    expect(statusWord("")).toBe("Not started");
  });
});

describe("run names", () => {
  it("numbers runs per pipeline by creation order", () => {
    const runs = [
      { id: "c", flow: "a", created_at: 30 },
      { id: "b", flow: "b", created_at: 20 },
      { id: "a", flow: "a", created_at: 10 },
      { id: "d", flow: "a", created_at: 30 },
    ];
    const n = runNumbers(runs);
    expect(n.get("a")).toBe(1);
    expect(n.get("c")).toBe(2);
    expect(n.get("d")).toBe(3);
    expect(n.get("b")).toBe(1);
    expect(runName("a", n.get("d"))).toBe("a #3");
    expect(runName("a", undefined)).toBe("a");
  });
});

describe("fieldLabel and plainError", () => {
  it("labels keys", () => {
    expect(fieldLabel("next_steps")).toBe("Next steps");
    expect(fieldLabel("prUrl")).toBe("Pr url");
    expect(fieldLabel("title")).toBe("Title");
  });
  it("makes one sentence of an error", () => {
    expect(plainError("PermanentError: shell.run: exit 1\nstack…")).toBe("Shell.run: exit 1.");
    expect(plainError("")).toBe("Something went wrong.");
    expect(plainError("budget exceeded!")).toBe("Budget exceeded!");
  });
});

describe("plain terms", () => {
  it("names node kinds and engine terms plainly", async () => {
    const { TERMS, nodeKindWord, listWords } = await import("./words");
    expect(nodeKindWord("gate")).toBe("Approval step");
    expect(nodeKindWord("agent")).toBe("Agent");
    expect(nodeKindWord("new_kind")).toBe("New kind");
    expect(TERMS.harness).toBe("AI tool");
    expect(TERMS.payload).toBe("Input");
    expect(TERMS.defaults).toBe("Default AI");
    expect(listWords([])).toBe("");
    expect(listWords(["a"])).toBe("a");
    expect(listWords(["a", "b", "c"])).toBe("a, b and c");
  });
});

describe("harnessTitle", () => {
  it("names AI tools as people know them", () => {
    expect(harnessTitle("claude-code")).toBe("Claude Code");
    expect(harnessTitle("builtin")).toBe("Built-in");
    expect(harnessTitle("my-tool")).toBe("my-tool");
    expect(harnessTitle(undefined)).toBe("");
  });
});
