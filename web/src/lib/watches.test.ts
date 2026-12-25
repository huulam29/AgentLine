import { describe, expect, it } from "vitest";
import { folderName, watchBlocked, watchLine, type WatchRow } from "./watches";

const row = (over: Partial<WatchRow> = {}): WatchRow => ({
  name: "offers",
  pipeline: "offers",
  issues: 0,
  setup: null,
  folder: "~/Documents/Offers",
  into: null,
  input: null,
  enabled: true,
  stopped: null,
  problems: [],
  last_run: null,
  ...over,
});

describe("watched folders", () => {
  it("names a folder by its last part", () => {
    expect(folderName("~/Documents/Offers/")).toBe("Offers");
    expect(folderName("C:\\Users\\Kim\\In")).toBe("In");
    expect(folderName("/")).toBe("/");
  });
  it("says on the card what happens", () => {
    expect(watchLine(row())).toBe("Starts for new files in Offers");
    expect(watchLine(row({ enabled: false, stopped: "x" }))).toBe("Folder Offers paused");
    expect(watchLine(row({ stopped: "There is no folder" }))).toContain("can't run now");
  });
  it("gives the first reason nothing starts", () => {
    expect(watchBlocked(row())).toBeNull();
    expect(watchBlocked(row({ issues: 2, stopped: "x" }))).toContain("needs fixing");
    expect(watchBlocked(row({ stopped: "The last 5 runs failed" }))).toBe("The last 5 runs failed");
  });
});
