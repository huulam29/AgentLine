import { describe, expect, it } from "vitest";
import { lightWhilePrinting } from "./print";

describe("lightWhilePrinting", () => {
  it("prints in light colors and puts the theme back", () => {
    const win = new EventTarget();
    const root = { dataset: { theme: "dark" } } as unknown as HTMLElement;
    const stop = lightWhilePrinting(win, root);
    win.dispatchEvent(new Event("beforeprint"));
    expect(root.dataset.theme).toBe("light");
    win.dispatchEvent(new Event("afterprint"));
    expect(root.dataset.theme).toBe("dark");
    win.dispatchEvent(new Event("beforeprint"));
    stop(); // left the page while the print window was open
    expect(root.dataset.theme).toBe("dark");
  });
});
