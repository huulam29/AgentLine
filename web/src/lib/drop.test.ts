import { describe, expect, it } from "vitest";
import { droppedFiles } from "./drop";

const f = (name: string) => ({ name }) as File;
const file = (name: string) => ({ isFile: true, isDirectory: false, name, file: (ok: (x: File) => void) => ok(f(name)) });
const folder = (name: string, parts: { name: string }[][]) => ({
  isFile: false,
  isDirectory: true,
  name,
  createReader: () => {
    const left = [...parts, []];
    return { readEntries: (ok: (e: unknown[]) => void) => ok(left.shift() ?? []) };
  },
});
const drop = (entries: { name: string }[]) =>
  ({ files: entries.map((e) => f(e.name)), items: entries.map((e) => ({ kind: "file", webkitGetAsEntry: () => e })) }) as unknown as DataTransfer;
const names = async (entries: { name: string }[]) => (await droppedFiles(drop(entries))).map((x) => x.name);

describe("a drop", () => {
  it("is its files", async () => {
    expect(await names([file("b.txt"), file("a.txt")])).toEqual(["b.txt", "a.txt"]);
  });
  it("opens a folder, in the order of the names, without hidden files", async () => {
    const letters = folder("letters", [[file("10.pdf"), file(".DS_Store")], [file("2.pdf"), folder("more", [[file("x.txt")]])], [file("~$2.docx")]]);
    expect(await names([file("first.txt"), letters])).toEqual(["first.txt", "2.pdf", "10.pdf", "x.txt"]);
  });
  it("is nothing when the folder is empty", async () => {
    expect(await names([folder("empty", [])])).toEqual([]);
  });
});
