import { describe, expect, it } from "vitest";
import type { ArtifactValue } from "../types";
import { ArtifactCache } from "./artifacts";

const value = (hash: string) => ({ hash }) as unknown as ArtifactValue;

describe("ArtifactCache", () => {
  it("reads each artifact once and forgets the one unused longest", async () => {
    const reads: string[] = [];
    const c = new ArtifactCache(async (h) => (reads.push(h), value(h)), 2);
    await Promise.all([c.get("a"), c.get("a")]);
    await c.get("b");
    await c.get("a"); // used again: b is now the oldest
    await c.get("c");
    await c.get("a");
    expect(reads).toEqual(["a", "b", "c"]);
    await c.get("b");
    expect(reads).toEqual(["a", "b", "c", "b"]);
  });
  it("tries a failed read again", async () => {
    let n = 0;
    const c = new ArtifactCache(async (h) => {
      if (!n++) throw new Error("offline");
      return value(h);
    });
    await expect(c.get("a")).rejects.toThrow("offline");
    await expect(c.get("a")).resolves.toEqual({ hash: "a" });
  });
});
