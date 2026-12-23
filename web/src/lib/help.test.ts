import source from "../../../docs/user-guide.md?raw";
import { describe, expect, it } from "vitest";
import { buildCommands } from "./commands";
import { helpHref, helpTargets, parseGuide, searchGuide, shortcutGroups, unwrap } from "./help";
import { MORE_NAV, PRIMARY_NAV } from "./nav";

const guide = parseGuide(source);

describe("the guide in the app", () => {
  it("splits into titled sections without numbers, installing last", () => {
    expect(guide.length).toBeGreaterThan(8);
    expect(guide.every((s) => s.title && s.body && !/^\d/.test(s.title))).toBe(true);
    expect(guide.at(-1)!.id).toBe("install");
  });
  it("leaves a heading inside a code sample alone", () => {
    expect(parseGuide("## 1. A\n```text\n## not a topic\n```\n## 2. B\nb").map((s) => s.title)).toEqual(["A", "B"]);
  });
  it("joins wrapped lines, not code, tables or list items", () => {
    expect(unwrap("one\ntwo\n\n- a\n  b\n- c\n```\nx\ny\n```\nafter\nthat\n| 1 |\n| 2 |")).toBe(
      "one two\n\n- a b\n- c\n```\nx\ny\n```\nafter that\n| 1 |\n| 2 |",
    );
  });
  it("has the section each page's help opens", () => {
    const ids = guide.map((s) => s.id);
    for (const t of helpTargets()) expect(ids).toContain(t);
    for (const p of [...PRIMARY_NAV, ...MORE_NAV]) {
      if (p.view !== "help") expect(helpHref(p.view), p.view).toMatch(/^#\/help\/./);
    }
    expect(helpHref("nowhere")).toBe("#/help");
  });
});

describe("searching help", () => {
  it("needs every word, titles first, with the words in the snippet", () => {
    const hits = searchGuide(guide, "monthly BUDGET");
    expect(hits[0].section.id).toBe("costs-and-the-background-ai-budget");
    expect(hits[0].snippet.toLowerCase()).toContain("budget");
    expect(hits[0].snippet.length).toBeLessThan(160);
    expect(searchGuide(guide, "monthly zebra")).toEqual([]);
    expect(searchGuide(guide, "  ")).toEqual([]);
  });
});

describe("shortcuts", () => {
  it("lists every key the commands answer to", () => {
    const listed = shortcutGroups("⌘").flatMap((g) => g.items.map((i) => i.keys.join(" ").toLowerCase()));
    const deps = { go: () => {}, refresh: () => {}, restartEngine: () => {}, toggleChat: () => {}, showShortcuts: () => {}, chatKey: "⌘ J" };
    for (const c of buildCommands(deps)) if (c.shortcut) expect(listed, c.title).toContain(c.shortcut.toLowerCase());
  });
});
