// Failure triage (engine: agentline/triage.py): the record's types and the pure helpers the
// run view, Problems and the Chat card share (tested in triage.test.ts).
import type { AssistantAction, ChatReply } from "./assistant";
import type { BackgroundSettings } from "./jobs";

export type Verdict = "ai-instruction" | "infrastructure" | "external";

export interface TriageRecord {
  id: string;
  run: string;
  flow: string;
  node: string | null;
  execution: string | null;
  trigger: string;
  manual: boolean;
  status: "running" | "done" | "failed" | "skipped";
  verdict: Verdict | null;
  summary: string;
  reasoning: string;
  /** how to fix it, for a failure recognised without a model call (a setting to set) */
  fix?: string | null;
  /** classified locally from the error text (no model call, no cost) */
  local?: boolean;
  lesson: string;
  report: { title: string; body: string; markdown: string } | null;
  actions: AssistantAction[];
  issue: number | null;
  github: { repo?: string; number?: number; url?: string; comment?: boolean } | null;
  github_error: string | null;
  fingerprint: string | null;
  pipeline: string | null;
  harness: string | null;
  /** records made before phase 35 name the harness here */
  agent?: string | null;
  model: string | null;
  cost_usd: number;
  error: string | null;
  created_at: number;
  updated_at: number;
  /** a crash / error report's id: an app report made without a model call */
  incident?: string;
  incident_count?: number;
}

export interface GithubStatus {
  repo: string | null;
  token_set: boolean;
  ready: boolean;
  auto: boolean;
  error: string | null;
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  "ai-instruction": "The instructions",
  infrastructure: "Agentline itself",
  external: "Something outside",
};

const VERDICT_HELP: Record<Verdict, string> = {
  "ai-instruction": "The pipeline's instructions led the AI wrong. Change them, and teach the Chat the lesson.",
  infrastructure: "A mistake in Agentline, not in your pipeline.",
  external: "Something outside Agentline: a service, a key or a missing program.",
};

export function verdictHelp(v: Verdict | null): string {
  return v ? VERDICT_HELP[v] : "";
}

/** The `<Status>` to show: a status for its tone (icon + color) and the word to print. */
export function triageStatus(r: Pick<TriageRecord, "status" | "verdict"> & { queued?: boolean }): { s: string; word: string } {
  if (r.status === "running" && r.queued) return { s: "pending", word: "Waiting to look into it" };
  if (r.status === "running") return { s: "running", word: "Looking for the cause" };
  if (r.status === "failed") return { s: "failed", word: "Couldn't find the cause" };
  if (r.status === "skipped") return { s: "skipped", word: "Not looked into" };
  if (r.verdict === "infrastructure") return { s: "dead", word: VERDICT_LABEL.infrastructure };
  if (r.verdict === "external") return { s: "waiting", word: VERDICT_LABEL.external };
  return { s: "needs-review", word: r.verdict ? VERDICT_LABEL[r.verdict] : "Cause" };
}

/** The newest triage of a node (or of the whole run when `node` is null/undefined). */
export function latestTriage(records: TriageRecord[], node?: string | null): TriageRecord | null {
  const mine = node ? records.filter((r) => r.node === node) : records;
  return mine.reduce<TriageRecord | null>((a, r) => (!a || r.created_at > a.created_at ? r : a), null);
}

/** The triage as a Chat message with its proposals as cards ("Open in Chat"). */
export function triageReply(r: TriageRecord): ChatReply {
  const where = r.node ? ` at ${r.node}` : "";
  const head = r.verdict
    ? `**Cause of the failure of run ${r.run}${where}: ${VERDICT_LABEL[r.verdict]}.** ${r.summary}`
    : `**Cause of the failure of run ${r.run}${where}: ${triageStatus(r).word}.** ${r.error ?? ""}`;
  const parts = [head.trim()];
  if (r.reasoning) parts.push(r.reasoning);
  if (r.github?.url) parts.push(`Reported on GitHub: ${r.github.url}`);
  else if (r.report) parts.push("The report is on the run's issue in Problems.");
  if (r.actions.length) parts.push("Apply what you agree with:");
  return {
    message: parts.join("\n\n"),
    choices: [],
    actions: r.actions,
    harness: r.harness ?? r.agent ?? "",
    model: r.model,
    cost_usd: r.cost_usd,
  };
}

/** "Copy as GitHub issue": a title line and the report, ready to paste into a new issue. */
export function githubIssueMarkdown(r: TriageRecord): string {
  if (!r.report) return "";
  const title = r.report.title || r.summary || "pipeline failure";
  return `# [triage] ${title}\n\n${r.report.markdown}\n`;
}

/** What the report line says: where it went, or how to send it. */
export function reportLine(r: TriageRecord, gh: GithubStatus | null): string {
  if (r.verdict !== "infrastructure" || !r.report) return "";
  if (r.github?.url) return r.github.comment ? `Added to ${r.github.url}` : `Reported: ${r.github.url}`;
  if (r.github_error) return `GitHub said no: ${r.github_error}`;
  if (gh?.ready) return `Ready to report on ${gh.repo}`;
  if (gh?.error) return `[report] github_repo: ${gh.error}`;
  const missing = [
    ...(gh?.repo ? [] : ['github_repo = "owner/name" under [report] in agentline.toml']),
    ...(gh?.token_set ? [] : ["the GITHUB_TOKEN key"]),
  ];
  return `Saved on the run's issue. To report on GitHub, set ${missing.join(" and ")}.`;
}

/** Whether the run view offers "Triage" for a node / run status. */
export function canTriage(status: string | undefined): boolean {
  return status === "dead" || status === "needs-review" || status === "failed" || status === "done";
}

/** Where an app report comes from: "Crash report (app_crash), seen 2×", "Chat harness report"
 * (something the built-in Chat harness couldn't handle) or "Run r1 at build". */
export function appReportSource(r: TriageRecord): string {
  const seen = (r.incident_count ?? 1) > 1 ? `, seen ${r.incident_count}×` : "";
  if (r.incident && r.trigger === "chat-harness") return `Chat harness report${seen}`;
  if (r.incident) return `Crash report (${r.trigger})${seen}`;
  return `Run ${r.run}${r.node ? ` at ${r.node}` : ""}`;
}

/** Whether failures are triaged on their own: the `[background] triage` switch, a budget above
 * $0, and not turned off for the engine by AGENTLINE_TRIAGE=off. */
export function autoTriageOn(b: Pick<BackgroundSettings, "triage" | "daily_budget_usd" | "env_off"> | null): boolean | null {
  if (!b) return null;
  return b.triage && b.daily_budget_usd > 0 && !b.env_off.triage;
}

/** What the triage panel says before anything was triaged, true to the real setting (phase 72):
 * `auto` null while the setting is loading. `offerTurnOn`: link to Settings → General. */
export function triageIntro(failed: boolean, auto: boolean | null): { text: string; button: string; offerTurnOn: boolean } {
  if (!failed) {
    return {
      text: "Does the result look wrong? The AI can look for the reason and suggest a fix.",
      button: "Find the cause",
      offerTurnOn: false,
    };
  }
  if (auto === true) {
    return {
      text: "The AI looks into failures by itself, so the cause appears here soon. It costs a little, counted as this run's cost.",
      button: "Look now",
      offerTurnOn: false,
    };
  }
  return {
    text: "The AI can find out why this failed and suggest a fix. That is one AI call, counted as this run's cost.",
    button: "Find the cause",
    offerTurnOn: auto === false,
  };
}
