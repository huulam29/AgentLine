// The user guide inside the app (spec 016): docs/user-guide.md is bundled with the web UI, so
// help works offline and always matches the version that is running.
import { inlineText, parseMarkdown, type Block } from "./markdown";

export interface HelpSection {
  /** the heading's anchor without its number: "4. Approve" -> "approve" */
  id: string;
  title: string;
  /** Markdown under the heading */
  body: string;
  /** the same as plain text, for the search */
  text: string;
}

const slug = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

function blockText(b: Block): string {
  switch (b.t) {
    case "p":
    case "h":
    case "quote":
      return inlineText(b.c);
    case "code":
      return b.v;
    case "list":
      return b.items.map((i) => inlineText(i.c)).join("\n");
    default:
      return "";
  }
}

/** The file is wrapped at 100 columns; on screen a line break would show. Joins each line to the
 * one it continues, leaving code, tables, headings and new list items alone. */
export function unwrap(md: string): string {
  const out: string[] = [];
  let fenced = false;
  let open = false; // the last line is text that the next one can continue
  for (const line of md.split("\n")) {
    const fence = /^\s*```/.test(line);
    const starts = fence || !line.trim() || /^\s*([-*+]\s|\d+[.)]\s|[|>#])/.test(line);
    if (!fenced && open && !starts) out[out.length - 1] += ` ${line.trim()}`;
    else out.push(line);
    if (fence) fenced = !fenced;
    open = !fenced && !fence && !!line.trim() && !/^\s*[|#]/.test(line);
  }
  return out.join("\n");
}

/** The guide's `## ` sections in reading order. Installing comes last: whoever reads this in the
 * app has done it. */
export function parseGuide(md: string): HelpSection[] {
  const parts: string[] = [];
  let fenced = false;
  for (const line of md.replace(/\r\n?/g, "\n").split("\n")) {
    if (/^\s*```/.test(line)) fenced = !fenced;
    if (!fenced && line.startsWith("## ")) parts.push(line.slice(3));
    else if (parts.length) parts[parts.length - 1] += `\n${line}`;
  }
  const out = parts.map((p) => {
    const nl = p.indexOf("\n");
    const title = (nl < 0 ? p : p.slice(0, nl)).replace(/^\d+\.\s*/, "").trim();
    const body = nl < 0 ? "" : unwrap(p.slice(nl + 1).trim());
    return { id: slug(title), title, body, text: parseMarkdown(body).map(blockText).join("\n") };
  });
  return [...out.filter((s) => s.id !== "install"), ...out.filter((s) => s.id === "install")];
}

export interface HelpHit {
  section: HelpSection;
  /** the first place the words appear, cut to a line */
  snippet: string;
}

const terms = (q: string) => q.toLowerCase().split(/\s+/).filter(Boolean);

/** Sections holding every typed word; those with a word in the title first. */
export function searchGuide(sections: HelpSection[], query: string): HelpHit[] {
  const words = terms(query);
  if (!words.length) return [];
  const hits = sections
    .filter((s) => {
      const hay = `${s.title}\n${s.text}`.toLowerCase();
      return words.every((w) => hay.includes(w));
    })
    .map((section) => ({ section, snippet: snippet(section.text, words) }));
  const inTitle = (h: HelpHit) => (words.some((w) => h.section.title.toLowerCase().includes(w)) ? 0 : 1);
  return hits.sort((a, b) => inTitle(a) - inTitle(b)); // stable: reading order otherwise
}

function snippet(text: string, words: string[]): string {
  const flat = text.replace(/\s+/g, " ").trim();
  const low = flat.toLowerCase();
  const found = words.map((w) => low.indexOf(w)).filter((i) => i >= 0);
  const at = found.length ? Math.min(...found) : 0;
  const from = at <= 50 ? 0 : flat.indexOf(" ", at - 50) + 1;
  const cut = flat.slice(from, from + 150);
  return `${from ? "…" : ""}${cut}${from + 150 < flat.length ? "…" : ""}`;
}

// Which section answers "what is this page?" for each page of the app.
const FOR_VIEW: Record<string, string> = {
  today: "see-what-needs-you",
  pipelines: "make-more-pipelines",
  runs: "read-the-result",
  compare: "compare-two-runs",
  approvals: "approve",
  settings: "connect-an-ai-provider",
  problems: "needs-setup-what-it-means-and-how-to-fix-it",
  scheduled: "run-a-pipeline-on-a-schedule",
  lists: "run-a-whole-list",
  costs: "costs-and-the-background-ai-budget",
  logs: "problems-logs-and-the-rest-of-more",
  lessons: "problems-logs-and-the-rest-of-more",
  insights: "problems-logs-and-the-rest-of-more",
  "app-reports": "get-help-and-send-a-report",
};

/** The address of the help for a page (the help's start for a page without its own part). */
export const helpHref = (view: string): string => (FOR_VIEW[view] ? `#/help/${FOR_VIEW[view]}` : "#/help");

export const helpTargets = (): string[] => [...new Set(Object.values(FOR_VIEW))];

export interface Shortcut {
  keys: string[];
  does: string;
}

/** Every keyboard shortcut, grouped by where it works. `mod` is "⌘" or "Ctrl". */
export function shortcutGroups(mod: string): { title: string; items: Shortcut[] }[] {
  return [
    {
      title: "Anywhere",
      items: [
        { keys: [mod, "K"], does: "Find a page or an action by name" },
        { keys: [mod, "J"], does: "Show or hide the Chat" },
        { keys: ["N"], does: "Start a run" },
        { keys: ["?"], does: "Show these shortcuts" },
        { keys: ["/"], does: "Search your runs (on Runs)" },
        { keys: ["Esc"], does: "Close a window or menu" },
      ],
    },
    {
      title: "Go to a page (one key, then the other)",
      items: [
        { keys: ["G", "T"], does: "Today" },
        { keys: ["G", "P"], does: "Pipelines" },
        { keys: ["G", "R"], does: "Runs" },
        { keys: ["G", "A"], does: "Approvals" },
        { keys: ["G", "X"], does: "Problems" },
        { keys: ["G", "L"], does: "Logs" },
        { keys: ["G", "S"], does: "Settings" },
        { keys: ["G", "H"], does: "Help" },
      ],
    },
    {
      title: "While working",
      items: [
        { keys: [mod, "Enter"], does: "Start the run you filled in" },
        { keys: ["\\"], does: "Show or hide the side panels (Pipelines and Runs)" },
      ],
    },
  ];
}
