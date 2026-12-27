import { describe, expect, it } from "vitest";
import { aboutTime, stepLine, usualLine } from "./usual";

const u = { runs: 5, seconds: 41, usd: 0.024, steps: { write: 32, save: 0.2 } };

describe("what a run usually takes", () => {
  it.each([
    [0, "a few seconds"],
    [8, "about 10 seconds"],
    [41, "about 40 seconds"],
    [54.9, "about 50 seconds"],
    [55, "about a minute"],
    [90, "about 2 minutes"],
    [560, "about 9 minutes"],
    [1300, "about 20 minutes"],
    [3400, "about an hour"],
    [7300, "about 2 hours"],
  ])("%d s", (s, words) => expect(aboutTime(s)).toBe(words));

  it("says time and cost, and leaves out a cost nobody knows", () => {
    expect(usualLine(u)).toBe("Usually takes about 40 seconds and costs about $0.02.");
    expect(usualLine({ ...u, usd: 0.004 })).toBe("Usually takes about 40 seconds and costs less than a cent.");
    expect(usualLine({ ...u, usd: 0 })).toBe("Usually takes about 40 seconds.");
    expect(usualLine(null)).toBe("");
  });

  it("says it for a step only when it's long enough to wait for", () => {
    expect(stepLine(u, "write")).toBe("This step usually takes about 30 seconds.");
    expect(stepLine(u, "save")).toBe("");
    expect(stepLine(u, "new")).toBe("");
    expect(stepLine(null, "write")).toBe("");
  });
});
