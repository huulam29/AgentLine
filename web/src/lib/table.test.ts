import { describe, expect, it } from "vitest";
import { parseMarkdown } from "./markdown";
import { asTable, isFigure, tableMarkdown, tablesIn, toCsv } from "./table";

const tasks = [
  { task: "Pay | sign", owner: "Marcus", due: "13 March" },
  { task: "Call\nthe school", owner: "Ana" },
];

describe("asTable", () => {
  it("takes lists of flat objects, with every column any row has", () => {
    expect(asTable(tasks)).toEqual({
      keys: ["task", "owner", "due"],
      rows: [["Pay | sign", "Marcus", "13 March"], ["Call\nthe school", "Ana", undefined]],
    });
    expect(asTable([{ option: "A", pros: ["x", "y"] }])).not.toBeNull(); // short lists fit a cell
  });
  it("leaves everything else to the list view", () => {
    for (const v of [[], ["a"], {}, "x", null, [{ a: 1 }, 2], [{ a: { b: 1 }, c: 1 }], [{ only: 1 }], [{ a: "x".repeat(700), b: 1 }]]) {
      expect(asTable(v)).toBeNull();
    }
  });
});

it("tableMarkdown reads back as the same table", () => {
  const [b] = parseMarkdown(tableMarkdown(asTable(tasks)!));
  expect(b).toMatchObject({ t: "table", rows: [[[{ v: "Pay | sign" }], [{ v: "Marcus" }], [{ v: "13 March" }]], [[{ v: "Call" }, { t: "br" }, { v: "the school" }], [{ v: "Ana" }], []]] });
});

it("tablesIn finds structured and Markdown tables with their titles", () => {
  const found = tablesIn({ title: "x", tasks, note: "See\n\n| a | b |\n|---|---|\n| 1 | **2** |" });
  expect(found.map((t) => t.title)).toEqual(["Tasks", "Note"]);
  expect(found[0].rows[0]).toEqual(["Task", "Owner", "Due"]);
  expect(found[1].rows).toEqual([["a", "b"], ["1", "2"]]);
});

it("toCsv quotes, keeps numbers and disarms formulas", () => {
  expect(toCsv([["a", 'say "hi", ok'], ["-3.5", "=HYPERLINK(1)"], ["+1 555", "x\ny"]])).toBe(
    '\uFEFFa,"say ""hi"", ok"\r\n-3.5,\'=HYPERLINK(1)\r\n\'+1 555,"x\ny"\r\n',
  );
});

it("keeps dates and amounts on one line", () => {
  expect(["2026-03-10", "1,234.50", "7:41", "12 %", 5].every(isFigure)).toBe(true);
  expect(["Print & Paper", "", "-", "12 March", "1234567890 1234567890", null].some(isFigure)).toBe(false);
});
