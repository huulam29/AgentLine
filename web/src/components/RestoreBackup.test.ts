import { describe, expect, it } from "vitest";
import { describeBackup, reloadWhenBack } from "./RestoreBackup";

describe("restore from backup", () => {
  it("reloads once the engine went away and came back", async () => {
    const seen = [true, false, false, true];
    let reloads = 0;
    const ok = await reloadWhenBack(async () => seen.shift() ?? true, () => reloads++, 0);
    expect(ok).toBe(true);
    expect(reloads).toBe(1);
    expect(seen).toEqual([]);
  });
  it("names the backup by its date", () => {
    expect(describeBackup(null)).toBe("the backup");
    expect(describeBackup({ created: "not a date", version: null, from_home: null, secrets: false, notes: [] })).toBe("the backup from not a date");
  });
});
