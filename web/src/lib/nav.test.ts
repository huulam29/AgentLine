import { describe, expect, it } from "vitest";
import { buildCommands } from "./commands";
import { MORE_NAV, PRIMARY_NAV, badgeCount, inMore, menuCount, moreCount, pageName } from "./nav";

describe("navigation for 1.0", () => {
  it("names every page", () => {
    for (const i of [...PRIMARY_NAV, ...MORE_NAV]) expect(pageName(i.view)).toBe(i.title);
    expect(pageName("fix")).toBe("Problems");
  });
  it("shows five pages in the top bar", () => {
    expect(PRIMARY_NAV.map((i) => i.title)).toEqual(["Today", "Pipelines", "Runs", "Approvals", "Settings"]);
  });
  it("keeps every other page under More, each with a route and a sentence", () => {
    expect(MORE_NAV.map((i) => i.view).sort()).toEqual(["app-reports", "costs", "help", "insights", "lessons", "lists", "logs", "problems", "scheduled"]);
    for (const i of MORE_NAV) {
      expect(i.href).toBe(`#/${i.view}`);
      expect(i.help).toBeTruthy();
    }
    expect(inMore("logs")).toBe(true);
    expect(inMore("runs")).toBe(false);
  });
  it("badges approvals in the bar and problems on More", () => {
    const counts = { approvals: 2, problems: 3 };
    expect(badgeCount(PRIMARY_NAV[3], counts)).toBe(2);
    expect(badgeCount(PRIMARY_NAV[0], counts)).toBe(0);
    expect(moreCount(counts)).toBe(3);
    expect(menuCount(counts)).toBe(5); // the narrow-window Menu holds every page
  });
  it("every page still has a command palette entry", () => {
    const cmds = buildCommands({ go: () => {}, refresh: () => {}, restartEngine: () => {}, toggleChat: () => {}, showShortcuts: () => {}, chatKey: "⌘J" });
    const ids = new Set(cmds.map((c) => c.id));
    for (const i of [...PRIMARY_NAV, ...MORE_NAV]) expect(ids.has(i.view)).toBe(true);
  });
});
