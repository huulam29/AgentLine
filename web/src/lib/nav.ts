// The top bar for 1.0 (phase 66): four pages a newcomer needs, the rest under "More". Every
// page keeps its #/ route and its command palette entry; only where its link sits changes.

export type View =
  | "today"
  | "pipelines"
  | "runs"
  | "compare"
  | "lists"
  | "approvals"
  | "settings"
  | "problems"
  | "scheduled"
  | "app-reports"
  | "lessons"
  | "insights"
  | "costs"
  | "logs"
  | "help"
  | "fix";

export interface NavItem {
  view: View;
  title: string;
  href: string;
  /** one plain sentence: what the page is for (the More menu shows it) */
  help?: string;
  /** which count shows as a badge */
  badge?: "approvals" | "problems";
}

export const PRIMARY_NAV: NavItem[] = [
  { view: "today", title: "Today", href: "#/today" },
  { view: "pipelines", title: "Pipelines", href: "#/pipelines" },
  { view: "runs", title: "Runs", href: "#/runs" },
  { view: "approvals", title: "Approvals", href: "#/approvals", badge: "approvals" },
  { view: "settings", title: "Settings", href: "#/settings" },
];

export const MORE_NAV: NavItem[] = [
  { view: "scheduled", title: "Scheduled", href: "#/scheduled", help: "Pipelines that run by themselves, and when" },
  { view: "lists", title: "Lists", href: "#/lists", help: "One pipeline, run once for every row of a list" },
  { view: "problems", title: "Problems", href: "#/problems", help: "Things that need fixing in your pipelines", badge: "problems" },
  { view: "lessons", title: "Lessons", href: "#/lessons", help: "What run reviews learned about each pipeline" },
  { view: "insights", title: "Insights", href: "#/insights", help: "Trends of finished runs: time, cost, failures, ratings" },
  { view: "costs", title: "Costs", href: "#/costs", help: "What the AI cost, and a monthly budget" },
  { view: "logs", title: "Logs", href: "#/logs", help: "The engine's log, for troubleshooting" },
  { view: "app-reports", title: "App reports", href: "#/app-reports", help: "Crash and error reports about the app itself" },
  { view: "help", title: "Help", href: "#/help", help: "How everything works, in plain words" },
];

export type Counts = { approvals: number; problems: number };

/** The More button is highlighted while one of its pages is open. */
export function inMore(view: string): boolean {
  return MORE_NAV.some((i) => i.view === view);
}

/** The count a nav item shows, or 0 for none. */
export function badgeCount(item: NavItem, counts: Counts): number {
  return item.badge ? counts[item.badge] : 0;
}

/** The count on the More button itself: what its items show, so nothing is hidden there. */
export function moreCount(counts: Counts): number {
  return MORE_NAV.reduce((n, i) => n + badgeCount(i, counts), 0);
}

/** The count on the narrow-window Menu button: every page's badge. */
export function menuCount(counts: Counts): number {
  return [...PRIMARY_NAV, ...MORE_NAV].reduce((n, i) => n + badgeCount(i, counts), 0);
}

/** What a page is called in the browser tab and to a screen reader. */
export function pageName(view: string): string {
  if (view === "compare") return "Compare two runs";
  if (view === "fix") return "Problems";
  return [...PRIMARY_NAV, ...MORE_NAV].find((i) => i.view === view)?.title ?? "Agentline Studio";
}

/** Pages that show their own first heading; the others get one only screen readers meet. */
export const OWN_HEADING: ReadonlySet<string> = new Set(["today", "compare", "lists", "help"]);
