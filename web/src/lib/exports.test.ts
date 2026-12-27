import { describe, expect, it } from "vitest";
import { docxBlocks, newEmail, onePageEach, plainText, saveChoices } from "./exports";

const MD = "## Tasks\n\nAsk **Ana**\nabout `x`\n\n1. one\n2. two\n   - deep\n3. three\n\n| a | b |\n|---|---|\n| 1 | *2* |\n\n> said";

describe("several results in one document", () => {
  it("puts each under its name on a page of its own", () => {
    const got = onePageEach([{ name: "A", text: "x" }, { name: "B", text: "y" }]);
    expect(got.map((b) => b.t)).toEqual(["h", "p", "page", "h", "p"]);
    expect(got[3]).toEqual({ t: "h", level: 1, runs: [{ text: "B" }] });
  });
});

describe("docxBlocks", () => {
  it("keeps headings, styles, list levels and tables", () => {
    const b = docxBlocks(MD);
    expect(b.map((x) => x.t)).toEqual(["h", "p", "li", "li", "li", "li", "table", "p"]);
    expect(b[1]).toEqual({ t: "p", runs: [{ text: "Ask " }, { text: "Ana", bold: true }, { text: "\n" }, { text: "about " }, { text: "x", code: true }] });
    expect(b.slice(2, 6).map((x) => x.t === "li" && [x.ordered, x.depth, x.list])).toEqual([[true, 0, 1], [true, 0, 1], [false, 1, 2], [true, 0, 1]]);
    expect(b[6]).toEqual({ t: "table", rows: [[[{ text: "a" }], [{ text: "b" }]], [[{ text: "1" }], [{ text: "2", italic: true }]]] });
    expect(b[7]).toMatchObject({ quote: true });
  });
});

it("plainText drops the marks and keeps the shape", () => {
  expect(plainText(MD)).toBe("Tasks\nAsk Ana\nabout x\n\n1. one\n2. two\n  - deep\n3. three\n\na | b\n1 | 2\n\nsaid");
});

it("saveChoices offers one Excel file for all tables", () => {
  const rows = [{ task: "a", owner: "b" }];
  const c = saveChoices("Réunion #3", "x", [{ tasks: rows, more: { tasks: rows } }]);
  expect(c.map((x) => x.filename)).toEqual(["Réunion-3.docx", "Réunion-3.xlsx", "Réunion-3.txt", "Réunion-3.md"]);
  expect(c[1]).toMatchObject({ label: "Excel file, 2 tables", tables: [{ title: "Tasks", rows: [["Task", "Owner"], ["a", "b"]] }, { title: "Tasks" }] });
  expect(saveChoices("///", "x", ["y"]).map((x) => x.filename)).toEqual(["result.docx", "result.txt", "result.md"]);
});

it("newEmail fills in a short text, and has a long one pasted", () => {
  const short = newEmail("Notes\n& more", "**Zoë**\n\nx");
  expect(short.copy).toBeNull();
  const q = new URLSearchParams(short.href.slice("mailto:?".length));
  expect([q.get("subject"), q.get("body")]).toEqual(["Notes & more", "Zoë\r\n\r\nx"]);
  const long = newEmail("Notes", "é".repeat(500));
  expect(long.copy).toBe("é".repeat(500));
  expect(long.href).toContain("Paste%20the%20text");
});
