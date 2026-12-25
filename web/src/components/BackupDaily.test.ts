import { expect, it } from "vitest";
import { backupFolder } from "./BackupDaily";

it("backups get a folder of their own", () => {
  expect(backupFolder("/Users/ana/Dropbox")).toBe("/Users/ana/Dropbox/Agentline backups");
  expect(backupFolder("/Volumes/Disk/Backups")).toBe("/Volumes/Disk/Backups");
  expect(backupFolder("C:\\")).toBe("C:\\Agentline backups");
});
