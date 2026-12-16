import { describe, expect, it, vi } from "vitest";
import { followSystemTheme, themeFor } from "./theme";

describe("theme", () => {
  it("is light only when the system prefers light", () => {
    expect(themeFor(true)).toBe("light");
    expect(themeFor(false)).toBe("dark");
  });
  it("sets data-theme from the system and follows changes", () => {
    let listener: (() => void) | null = null;
    const mq = { matches: true, addEventListener: (_: string, f: () => void) => (listener = f), removeEventListener: vi.fn() };
    vi.stubGlobal("matchMedia", () => mq);
    const root = { dataset: {} as Record<string, string> } as unknown as HTMLElement;
    const off = followSystemTheme(root);
    expect(root.dataset.theme).toBe("light");
    mq.matches = false;
    listener!();
    expect(root.dataset.theme).toBe("dark");
    off();
    vi.unstubAllGlobals();
  });
});
