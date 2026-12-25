import { describe, expect, it } from "vitest";
import { nextInside } from "./windowKeys";

describe("Tab in a window", () => {
  const all = ["a", "b", "c"];
  it("goes round at the ends", () => {
    expect(nextInside(all, "c", false)).toBe("a");
    expect(nextInside(all, "a", true)).toBe("c");
  });
  it("leaves the steps between to the browser", () => {
    expect(nextInside(all, "b", false)).toBeNull();
    expect(nextInside(all, "b", true)).toBeNull();
  });
  it("comes in from outside", () => {
    expect(nextInside(all, "page", false)).toBe("a");
    expect(nextInside(all, null, true)).toBe("c");
    expect(nextInside([], null, false)).toBeNull();
  });
});
