import { describe, expect, it } from "vitest";
import guide from "../../../docs/user-guide.md?raw";
import { inlineText, listTree, looksLikeMarkdown, parseInline, parseMarkdown, safeHref, splitRow, type Block, type ListTree } from "./markdown";

type List = Extract<Block, { t: "list" }>;
type Table = Extract<Block, { t: "table" }>;

/** "1.a 2.b(-x -y) 3.c": the kinds, numbers and nesting a reader sees. */
function outline(t: ListTree): string {
  return t.items
    .map((it, i) => `${t.ordered ? `${t.start + i}.` : "-"}${inlineText(it.c)}${it.lists.map((l) => `(${outline(l)})`).join("")}`)
    .join(" ");
}
const lists = (md: string) => parseMarkdown(md).map((b) => (b.t === "list" ? outline(listTree(b)) : b.t));

describe("parseInline", () => {
  it("reads bold, italic and inline code", () => {
    expect(parseInline("a **Goal** and *why* with `x = 1`")).toEqual([
      { t: "text", v: "a " },
      { t: "strong", c: [{ t: "text", v: "Goal" }] },
      { t: "text", v: " and " },
      { t: "em", c: [{ t: "text", v: "why" }] },
      { t: "text", v: " with " },
      { t: "code", v: "x = 1" },
    ]);
  });

  it("keeps snake_case words and lone stars as text", () => {
    expect(parseInline("my_var_name and 2 * 3 * 4")).toEqual([{ t: "text", v: "my_var_name and 2 * 3 * 4" }]);
  });

  it("nests italic inside bold", () => {
    expect(parseInline("**a _b_**")).toEqual([
      { t: "strong", c: [{ t: "text", v: "a " }, { t: "em", c: [{ t: "text", v: "b" }] }] },
    ]);
  });

  it("links https only", () => {
    expect(parseInline("[docs](https://example.com/a)")).toEqual([
      { t: "link", href: "https://example.com/a", c: [{ t: "text", v: "docs" }] },
    ]);
    expect(parseInline("[bad](javascript:alert(1))")).toEqual([
      { t: "text", v: "bad" },
      { t: "text", v: ")" },
    ]);
    expect(parseInline("[plain](http://example.com)")).toEqual([{ t: "text", v: "plain" }]);
  });

  it("links bare https addresses without the trailing period", () => {
    const out = parseInline("See https://example.com/x.");
    expect(out[1]).toEqual({ t: "link", href: "https://example.com/x", c: [{ t: "text", v: "https://example.com/x" }] });
    expect(out[2]).toEqual({ t: "text", v: "." });
  });

  it("turns single newlines into line breaks and honours escapes", () => {
    expect(parseInline("a\nb \\*c\\*")).toEqual([{ t: "text", v: "a" }, { t: "br" }, { t: "text", v: "b *c*" }]);
  });
});

describe("parseMarkdown", () => {
  it("splits paragraphs, headings, lists and code", () => {
    const md = "# Plan\n\nFirst line\nsecond line\n\n- one\n- two\n  more\n\n1. a\n2. b\n\n```ts\nconst x = '<b>';\n```";
    const b = parseMarkdown(md);
    expect(b.map((x) => x.t)).toEqual(["h", "p", "list", "list", "code"]);
    expect(b[2]).toMatchObject({ t: "list", ordered: false, items: [{ depth: 0 }, { depth: 0 }] });
    expect(inlineText((b[2] as Extract<Block, { t: "list" }>).items[1].c)).toBe("two\nmore");
    expect(b[3]).toMatchObject({ t: "list", ordered: true, start: 1 });
    expect(b[4]).toEqual({ t: "code", lang: "ts", v: "const x = '<b>';" });
  });

  it("nests deeper items by indent", () => {
    const b = parseMarkdown("- a\n  - b\n- c");
    expect(b).toHaveLength(1);
    expect((b[0] as { items: { depth: number }[] }).items.map((x) => x.depth)).toEqual([0, 1, 0]);
  });

  it("reads quotes and rules and an unclosed fence", () => {
    expect(parseMarkdown("> hi\n> there\n\n---\n\n```\nopen").map((x) => x.t)).toEqual(["quote", "hr", "code"]);
  });

  it("keeps HTML as text", () => {
    expect(parseMarkdown("<script>x</script>")).toEqual([{ t: "p", c: [{ t: "text", v: "<script>x</script>" }] }]);
  });
});

describe("odd text stays quick", () => {
  // each took seconds to minutes when a pattern could look at the same characters again and again
  it.each([
    ["a heading with many spaces", "# a" + " ".repeat(20000) + "b"],
    ["empty lines", "a" + "\n".repeat(20000) + "b"],
    ["marks that never close", "**a [a __a ".repeat(4000)],
    ["a table line with spaces", "a|b\n|-" + " ".repeat(20000) + "x"],
  ])("%s", (_, text) => {
    const start = performance.now();
    parseMarkdown(text);
    looksLikeMarkdown(text);
    expect(performance.now() - start).toBeLessThan(1500);
  });
  it("headings lose their closing marks only", () => {
    expect(parseMarkdown("## Plan ##  ")).toEqual([{ t: "h", level: 2, c: [{ t: "text", v: "Plan" }] }]);
    expect(parseMarkdown("# Notes on C#")).toEqual([{ t: "h", level: 1, c: [{ t: "text", v: "Notes on C#" }] }]);
  });
});

describe("nested lists", () => {
  it("keeps bullets under a numbered step, and the numbering after them", () => {
    expect(lists("1. a\n2. b\n   - x\n   - y\n3. c")).toEqual(["1.a 2.b(-x -y) 3.c"]);
  });
  it("numbers inside bullets, three levels, and back out", () => {
    expect(lists("- a\n  1. x\n  2. y\n     - deep\n- b")).toEqual(["-a(1.x 2.y(-deep)) -b"]);
    expect(lists("- a\n\t- b\n\t\t- c\n- d")).toEqual(["-a(-b(-c)) -d"]);
  });
  it("two kinds at the same inner level are two lists in the same item", () => {
    expect(lists("1. a\n   - x\n   1. y\n2. b")).toEqual(["1.a(-x)(1.y) 2.b"]);
  });
  it("goes on over blank lines and keeps an item's own text", () => {
    expect(lists("1. a\n\n   more\n\n   - x\n\n2. b")).toEqual(["1.a\nmore(-x) 2.b"]);
  });
  it("starts a new list for the other kind on the outer level", () => {
    expect(lists("- a\n1. b")).toEqual(["-a", "1.b"]);
    expect(lists("- a\n\ntext\n\n- b")).toEqual(["-a", "p", "-b"]);
  });
  it("numbering goes on after a code block between steps", () => {
    expect(lists("1. a\n   ```\n   x\n   ```\n2. b")).toEqual(["1.a", "code", "2.b"]);
  });
  it("survives odd indents", () => {
    expect(lists("   - a\n- b\n - c")).toEqual(["-a -b -c"]);
  });
});

describe("tables", () => {
  const table = (md: string) => {
    const b = parseMarkdown(md).find((x) => x.t === "table") as Table;
    return { head: b.head.map(inlineText), rows: b.rows.map((r) => r.map(inlineText)), align: b.align };
  };
  it("reads the header, alignment and rows", () => {
    expect(table("| Task | Owner | Cost |\n|:---|:---:|---:|\n| Call | Ana | 3 |\n| Pay | | 40 |\n\nafter")).toEqual({
      head: ["Task", "Owner", "Cost"],
      rows: [["Call", "Ana", "3"], ["Pay", "", "40"]],
      align: [null, "center", "right"],
    });
  });
  it("takes Markdown, escaped pipes and line breaks in cells", () => {
    const b = parseMarkdown("| a | b |\n|---|---|\n| **x** | `p \\| q`<br>r |")[0] as Table;
    expect(b.rows[0][0]).toEqual([{ t: "strong", c: [{ t: "text", v: "x" }] }]);
    expect(b.rows[0][1]).toEqual([{ t: "code", v: "p | q" }, { t: "br" }, { t: "text", v: "r" }]);
    expect(splitRow("a \\| b | c")).toEqual(["a | b", "c"]);
  });
  it("works without outer pipes, after a line of text, and evens out rows", () => {
    expect(parseMarkdown("Here:\na | b\n--- | ---\n1\n").map((x) => x.t)).toEqual(["p", "table", "p"]);
    expect(table("a | b\n--- | ---\n1 | 2 | 3\n4 |").rows).toEqual([["1", "2"], ["4", ""]]);
  });
  it("leaves text with pipes and rules alone", () => {
    expect(parseMarkdown("this | that\nmore").map((x) => x.t)).toEqual(["p"]);
    expect(parseMarkdown("a | b\n---\nc").map((x) => x.t)).toEqual(["p", "hr", "p"]);
  });
  it("shows HTML in a cell as text", () => {
    expect(table("| a |\n|---|\n| <img src=x onerror=alert(1)> |").rows).toEqual([["<img src=x onerror=alert(1)>"]]);
  });
});

describe("the user guide", () => {
  const blocks = parseMarkdown(guide);
  it("reads its tables and nested steps", () => {
    const text = (b: Block) => (b.t === "p" || b.t === "quote" ? inlineText(b.c) : "");
    expect(blocks.filter((b) => b.t === "table").length).toBeGreaterThan(0);
    for (const b of blocks) expect(text(b)).not.toMatch(/^\s*(\||[-*] |\d+\. )/m); // nothing left unread
    const nested = blocks.filter((b): b is List => b.t === "list" && b.items.some((x) => x.depth > 0));
    expect(nested.some((b) => b.ordered && listTree(b).items.some((x) => x.lists.some((l) => !l.ordered)))).toBe(true);
  });
});

describe("helpers", () => {
  it("safeHref", () => {
    expect(safeHref("https://a.b/c")).toBe("https://a.b/c");
    expect(safeHref("javascript:alert(1)")).toBeNull();
    expect(safeHref("not a url")).toBeNull();
  });
  it("looksLikeMarkdown", () => {
    expect(looksLikeMarkdown("**Goal**: ship")).toBe(true);
    expect(looksLikeMarkdown("- a\n- b")).toBe(true);
    expect(looksLikeMarkdown("a | b\n--- | ---\n1 | 2")).toBe(true);
    expect(looksLikeMarkdown("just a sentence.")).toBe(false);
  });
});
