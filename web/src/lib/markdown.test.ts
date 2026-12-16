import { describe, expect, it } from "vitest";
import { inlineText, looksLikeMarkdown, parseInline, parseMarkdown, safeHref, type Block } from "./markdown";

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

describe("helpers", () => {
  it("safeHref", () => {
    expect(safeHref("https://a.b/c")).toBe("https://a.b/c");
    expect(safeHref("javascript:alert(1)")).toBeNull();
    expect(safeHref("not a url")).toBeNull();
  });
  it("looksLikeMarkdown", () => {
    expect(looksLikeMarkdown("**Goal**: ship")).toBe(true);
    expect(looksLikeMarkdown("- a\n- b")).toBe(true);
    expect(looksLikeMarkdown("just a sentence.")).toBe(false);
  });
});
