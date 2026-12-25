// The editor in plain words (phase 70): a label and a help line for each node field, which
// fields sit under "Advanced", what a trigger means, and a graph card's one-line description
// with no `{{...}}` template syntax. Display only: the YAML keeps the engine's names.

import { fieldLabel } from "./words";

interface FieldWord {
  label: string;
  help?: string;
}

const FIELDS: Record<string, FieldWord> = {
  prompt: { label: "Instructions", help: "What the AI should do with what it gets." },
  description: { label: "Description", help: "One line on what this step does; the graph shows it." },
  uses: { label: "Action", help: "What this step does: read a page, save a file, send an email, run a command." },
  with: { label: "Options", help: "The action's settings." },
  for: { label: "Waits for", help: "The event this step waits for." },
  approvers: { label: "Who can approve", help: "People allowed to decide. Empty: anyone signed in." },
  output_schema: { label: "Output fields", help: "The named parts of the answer, so later steps can use each one. None: the answer is plain text." },
  skills: { label: "Skills", help: "Extra know-how the AI tool loads for this step." },
  allowed_tools: { label: "Allowed tools", help: "The only tools the AI tool may use in this step." },
  workspace: { label: "Code checkout", help: "Where the step works on a copy of a repository." },
  max_turns: { label: "Most AI turns", help: "Stop the AI after this many back-and-forth turns." },
  mcp: { label: "MCP servers", help: "Outside tools (MCP servers) this step may use." },
  for_each: { label: "Repeat for each", help: "Run the step once per item of this list (artifact.field)." },
  max_parallel: { label: "At most at once", help: "How many of the repeated steps run at the same time." },
  rerun: { label: "On rework, redo only", help: "When the pipeline loops back, run again only the items listed here (by id or position). The others keep their last result." },
  in: { label: "Reads", help: "The outputs of earlier steps this step reads." },
  out: { label: "Output name", help: "The name other steps use for this step's output." },
  max_attempts: { label: "Tries", help: "How many times to try before it needs you." },
  timeout: { label: "Time limit", help: "Stop the step after this long, like 10m." },
  budget_usd: { label: "Budget (USD)", help: "The most this step may spend." },
  effect: { label: "Side effect", help: "How the engine makes sure the action runs only once." },
  poll_every: { label: "Check every", help: "How often to look for the event, like 1m." },
  harness: { label: "AI tool" },
  model: { label: "Model" },
  runner: { label: "Low-level runner" },
  switch: { label: "Field to check", help: "<step>.<field>, like review.state" },
  mode: { label: "How it chooses" },
};

/** The fields a newcomer edits; everything else is under "Advanced". */
const BASIC = new Set(["prompt", "description", "uses", "with", "for", "approvers", "output_schema", "skills"]);

export function fieldWord(name: string, nodeType?: string): FieldWord {
  if (name === "prompt" && nodeType === "gate")
    return { label: "Question to approve", help: "What the person approving sees. {{step.field}} puts in an earlier step's output." };
  if (name === "prompt" && nodeType === "router") return { label: "What to decide", help: "The AI reads this and picks one of the ways on." };
  return FIELDS[name] ?? { label: fieldLabel(name) };
}

/** Whether a field sits under Advanced (required fields never do). */
export function isAdvancedField(name: string, required = false): boolean {
  return !required && !BASIC.has(name);
}

/** A pipeline's trigger in a sentence. */
export function triggerText(trigger: Record<string, unknown> | null | undefined): string {
  const t = trigger ?? {};
  const type = typeof t.type === "string" ? t.type : "manual";
  const source = typeof t.source === "string" ? t.source : "";
  const known: Record<string, string> = { github: "GitHub", jira: "Jira", slack: "Slack", kafka: "Kafka" };
  const named = source ? (known[source] ?? source.charAt(0).toUpperCase() + source.slice(1)) : "";
  if (type === "schedule") return "Runs on a schedule."; // the editor asks the server for the sentence
  if (type === "folder") return `Starts for each new file in ${typeof t.folder === "string" ? t.folder : "a folder"}.`;
  if (type === "poll") return `Starts when ${named || "a service"} has new work for you.`;
  if (type === "webhook") return `Starts when ${named || "another service"} sends an event${typeof t.event === "string" ? ` (${t.event})` : ""}.`;
  if (type === "kafka") return "Starts on each message from a Kafka topic.";
  if (type === "manual") return "Starts when you start a run.";
  return `Starts on a ${type} trigger.`;
}

/** Text without `{{...}}` templates (and the blank space they leave). */
export function withoutTemplates(s: string): string {
  return s
    .replace(/\{\{[\s\S]*?\}\}/g, " ")
    .replace(/[ \t]+/g, " ")
    .replace(/\s*\n\s*/g, " ")
    .replace(/\s+([?.!,:;])/g, "$1")
    .replace(/[:\-–]\s*$/, "")
    .trim();
}

const ACTION_WORDS: Record<string, string> = {
  "shell.run": "Runs a command",
  "github.open_pr": "Opens a pull request",
  "github.merge_pr": "Merges the pull request",
  "github.comment": "Comments on GitHub",
  "jira.comment": "Comments on the Jira issue",
  "jira.transition": "Moves the Jira issue",
  "env.deploy": "Deploys",
  "env.test": "Runs the tests",
  "web.read": "Reads a web page",
  "file.save": "Saves a file",
  "email.send": "Sends an email",
  "chat.send": "Sends a chat message",
  "chat.ask": "Asks in a chat app",
};

function short(s: string, n = 40): string {
  return s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s;
}

/** A graph card's line: the step's own `description`, else a plain sentence from its fields. */
export function nodeLine(type: string | undefined, f: Record<string, unknown>): string {
  const str = (v: unknown) => (typeof v === "string" ? v : "");
  const own = withoutTemplates(str(f.description));
  if (own) return short(own, 60);
  switch (type) {
    case "agent":
      return f.runner ? [str(f.runner), str(f.model)].filter(Boolean).join(" · ") : "";
    case "action": {
      const uses = str(f.uses);
      return ACTION_WORDS[uses] ?? uses;
    }
    case "router":
      if (f.mode === "llm" || (!f.switch && f.prompt)) return "The AI picks the way on";
      return f.switch ? short(`Picks the way on by ${str(f.switch)}`) : "Picks the way on";
    case "gate": {
      const p = withoutTemplates(str(f.prompt));
      return p && p.length >= 4 ? short(p) : "Waits for your approval";
    }
    case "wait": {
      const what = str(f.for);
      return what ? `Waits for ${what.replace(/[._]/g, " ")}` : "Waits";
    }
    case "chat":
      return "Talks with you";
    default:
      return "";
  }
}
