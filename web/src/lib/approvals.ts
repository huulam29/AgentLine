// The Approvals page's words (phase 70): a pipeline's title, a one-line summary of what is asked,
// and the decisions made, read by a person (run ids are secondary).


/** A pipeline's name as a title: "summarize-and-approve" -> "Summarize and approve". */
export { pipelineTitle } from "./titles";

const MD = /[*_`#>[\]]|!\[|\]\([^)]*\)/g;

/** The question's first line without Markdown, cut at `max` characters: what the card leads with. */
export function promptSummary(prompt: string | null | undefined, max = 140): string {
  const line = (prompt ?? "")
    .split("\n")
    .map((l) => l.replace(MD, "").replace(/\s+/g, " ").trim())
    .find((l) => l);
  if (!line) return "Approve to continue?";
  return line.length > max ? `${line.slice(0, max - 1).trimEnd()}…` : line;
}

/** Whether the question has more than its summary line (so the card offers "Show all"). */
export function promptHasMore(prompt: string | null | undefined): boolean {
  const lines = (prompt ?? "").split("\n").filter((l) => l.trim());
  return lines.length > 1 || (lines[0] ?? "").length > 140;
}

/** "3 min ago", "2 h ago", "yesterday", else the date. `now` in ms. */
export function ago(ts: number | null | undefined, now = Date.now()): string {
  if (!ts) return "";
  const s = Math.max(0, Math.round(now / 1000 - ts));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 2 * 86400) return "yesterday";
  return new Date(ts * 1000).toLocaleDateString();
}

/** "waiting since yesterday", "waiting for 2 h": for how long something waits. */
export function waitingFor(ts: number | null | undefined, now = Date.now()): string {
  const s = ago(ts, now);
  if (!s) return "waiting";
  if (s === "just now") return "asked just now";
  return s.endsWith(" ago") ? `waiting for ${s.slice(0, -4)}` : `waiting since ${s}`;
}

/** "by ann: too long" / "by ann": who decided and why, after the decision's word. */
export function decisionDetail(d: { by: string; comment: string }): string {
  return `by ${d.by}${d.comment ? `: ${d.comment}` : ""}`;
}
