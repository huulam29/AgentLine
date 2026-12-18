import { describe, expect, it } from "vitest";
import { connected, defaultChoice, harnessModelOptions, needsChoice } from "./setup";
import type { SetupHarness, SetupSource, SetupStatus } from "../types";

const src = (id: string, available: boolean): SetupSource => ({
  id, title: id, description: "", type: "openai-compatible", key: `${id.toUpperCase()}_KEY`,
  available, hint: "", local_models: [],
});
const harness = (id: string, available: boolean, cli: string | null, models: string[] = []): SetupHarness => ({
  id, kind: id, title: id === "builtin" ? "Built-in" : id, description: "", available, hint: "",
  models, model: models[0] ?? null, cli,
});
const status = (over: Partial<SetupStatus>): SetupStatus => ({
  ready: false, first_run: true, needs_setup: true, choice: null, assistant: null, managed: null,
  sources: [src("openrouter", false)], harnesses: [harness("claude-code", false, "claude"), harness("builtin", false, null)],
  ...over,
});

describe("first-run setup", () => {
  it("is connected once a provider works", () => {
    expect(connected(status({}))).toBe(false);
    expect(connected(status({ sources: [src("openrouter", true)] }))).toBe(true);
  });

  it("a CLI harness can keep its own model; the built-in one lists only working models", () => {
    expect(harnessModelOptions(harness("claude-code", true, "claude", ["opus"])).map((o) => o.value)).toEqual(["", "opus"]);
    expect(harnessModelOptions(harness("builtin", true, null, ["free", "auto"])).map((o) => o.value)).toEqual(["free", "auto"]);
  });

  it("picks the built-in AI tool silently when it has a model", () => {
    const hs = [harness("claude-code", true, "claude", ["opus"]), harness("builtin", true, null, ["free"])];
    const d = defaultChoice(status({ harnesses: hs }));
    expect(d?.harness.id).toBe("builtin");
    expect(d?.model).toBe("free");
  });

  it("falls back to Claude Code for a Claude subscription alone", () => {
    const hs = [harness("claude-code", true, "claude", ["sonnet"]), harness("builtin", true, null, [])];
    expect(defaultChoice(status({ harnesses: hs }))?.harness.id).toBe("claude-code");
    expect(defaultChoice(status({}))).toBeNull();
  });

  it("keeps a saved choice that can run", () => {
    const hs = [harness("claude-code", true, "claude"), harness("builtin", true, null, ["free"])];
    const s = status({ harnesses: hs, needs_setup: false, choice: { harness: "claude-code", model: null } });
    expect(defaultChoice(s)?.harness.id).toBe("claude-code");
    expect(needsChoice(s)).toBe(false);
    expect(needsChoice(status({ harnesses: hs }))).toBe(true);
  });
});
