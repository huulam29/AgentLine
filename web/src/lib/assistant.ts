// The editor assistant's state and pure helpers (tested in assistant.test.ts). The chat panel
// (components/Assistant.tsx) talks to /api/assistant; the editor publishes the open pipeline
// here and reloads when the assistant writes it.
import { withFiles, type FileText } from "./files";
import { listWords } from "./words";
import type { StepTrial } from "../api";
import { VERDICT_LABEL, type TriageRecord } from "./triage";
import type { Lesson, Probe, ReviewRecord } from "./review";
import { feedbackApi, requestReport, type Rating, type ReportFormat, type TelemetryStatus } from "./feedback";
import { isMacApp } from "./native";
import { type BackgroundChange, type BackgroundJob, type BackgroundSettings, jobsApi } from "./jobs";
import type { Person } from "./people";
import { listFromRows, type ListBody } from "./lists";
import { deletedWords, type RunFilter } from "./runList";
import { watchesApi, type WatchBody } from "./watches";
import { browserZone, CATCHUP_LABELS, schedulesApi, type Catchup, type ScheduleBody } from "./schedules";


type Why = { why?: string };
export type SettingAction = {
  type: "setting";
  section: "providers" | "models" | "harnesses" | "mcp";
  name: string;
  body: Record<string, unknown>;
} & Why;
export type KeyAction = { type: "key"; name: string } & Why;
export type FetchSkillsAction = { type: "fetch_skills" } & Why;
export type SkillAction = { type: "skill"; name: string; description?: string; body: string } & Why;
export type RetryAction = { type: "retry"; run: string; node?: string } & Why;
export type AskChangesAction = { type: "ask_changes"; run: string; feedback: string; fresh?: boolean } & Why;
export type TryAgainAction = { type: "try_again"; run: string; feedback?: string } & Why;
export type PipelineAction = {
  type: "pipeline";
  path: string;
  yaml: string;
  files?: Record<string, string>;
  summary?: string;
  exists?: boolean;
  /** from a run review: the review, the node it changes, how sure it is, its probe */
  review?: string;
  node?: string;
  confidence?: "high" | "medium" | "low";
  probe?: { status: Probe["status"]; verdict: Probe["verdict"]; reasoning: string };
};
export type PipelineLessonAction = {
  type: "pipeline_lesson";
  pipeline: string;
  node: string;
  component?: string;
  cue: string;
  lesson: string;
  evidence?: string;
  confidence?: string;
  review?: string;
  runs?: string;
};
export type MoreAction = (
  | { type: "delete_setting"; section: SettingAction["section"]; name: string; with_models?: boolean }
  | { type: "claude_logout"; provider: string }
  | { type: "source_models"; provider: string; models: string[] }
  | { type: "model_visibility"; model: string; hidden: boolean }
  | { type: "delete_key"; name: string }
  | { type: "chat_uses"; harness: string; model?: string | null }
  | { type: "chat_vision"; choice: string }
  | { type: "chat_instructions"; text: string }
  | { type: "teach_step"; pipeline: string; node: string; rule: string }
  | { type: "about_you"; text: string }
  | { type: "delete_skill"; name: string }
  | { type: "install_skills"; source: string; names?: string[] }
  | { type: "mcp_import"; items: { id: string; name?: string }[] }
  | { type: "chat_app"; platform: string; op: "pair" | "test" | "unlink" }
  | { type: "chat_notify"; gates?: boolean; failures?: boolean; done?: boolean; questions?: boolean; reviews?: boolean }
  | { type: "engine"; op: "restart" | "choose_folder" | "reveal" | "export_reports"; path?: string; target?: "data" | "pipelines" | "config" }
  | { type: "auto_backup"; on: boolean; folder?: string }
  | { type: "backup" }
  | { type: "restore_backup" }
  | { type: "setup_fix"; pipeline: string; name: string; label?: string; secret?: boolean; value?: string; placeholder?: string; help?: string; link?: string }
  | { type: "export"; pipeline: string }
  | { type: "import"; folder?: string; overwrite?: boolean; apply_settings?: boolean }
  | { type: "try_step"; pipeline: string; node: string; inputs?: Record<string, unknown> }
  | { type: "dry_run"; pipeline: string; payload?: unknown; routes?: Record<string, string[]> }
  | { type: "restore"; pipeline: string; commit: string }
  | { type: "delete_pipeline"; pipeline: string }
  /** `title` is the pipeline's, added by the server's check */
  | { type: "deleted_pipeline"; op: "restore" | "purge"; id: string; title?: string }
  | { type: "duplicate_pipeline"; pipeline: string; title?: string }
  | { type: "rename_pipeline"; pipeline: string; title: string }
  | {
      type: "schedule";
      op: "set" | "pause" | "resume" | "clear";
      pipeline: string;
      cron?: string;
      timezone?: string;
      catchup?: Catchup;
      input?: Record<string, unknown>;
      replace?: boolean;
      /** the schedule in words, added by the server's check */
      sentence?: string | null;
    }
  | {
      type: "watch_folder";
      op: "set" | "pause" | "resume" | "clear";
      pipeline: string;
      folder?: string;
      into?: string;
      input?: Record<string, unknown>;
      replace?: boolean;
    }
  | { type: "use_template"; template: string; name?: string; example?: boolean }
  | { type: "start_run"; pipeline: string; payload?: unknown; text?: string; files?: boolean }
  | { type: "run_list"; pipeline: string; files?: boolean; title?: string; rows?: Record<string, unknown>[]; shared?: Record<string, unknown> }
  /** `title` is the list's, added by the server's check */
  | { type: "list"; list: string; op: "pause" | "resume" | "stop" | "retry" | "use" | "again"; title?: string }
  | { type: "run_message"; run: string; text: string }
  | { type: "run_edit"; runs: string[]; title?: string; pinned?: boolean; archived?: boolean }
  | { type: "run_delete"; runs: string[] }
  | { type: "compare_runs"; runs: [string, string] }
  | { type: "find_runs"; search?: string; pipeline?: string; show?: string }
  | { type: "gate"; run: string; node: string; decision: "approve" | "reject"; comment?: string; edits?: Record<string, unknown> }
  | { type: "issue"; number: number; status?: string | null; note?: string; same?: boolean }
  | { type: "incident"; op: "delete" | "seen" | "clear"; id?: string }
  | { type: "budget"; monthly_usd: number | null }
  | { type: "triage"; run: string; node?: string }
  | { type: "lesson"; text: string }
  | { type: "report_issue"; triage: string }
  | { type: "github"; op?: "save" | "login" | "test"; repo?: string; auto?: boolean }
  | { type: "review"; run: string }
  | { type: "probe"; review: string; index: number }
  | { type: "conversation"; op: "archive" | "unarchive"; id: string }
  | { type: "feedback"; run: string; rating: Rating; comment?: string; node?: string | null }
  | { type: "run_report"; run: string; format?: ReportFormat }
  | {
      type: "telemetry";
      op?: "save" | "test";
      enabled?: boolean;
      endpoint?: string;
      service_name?: string;
      headers_secret?: string;
    }
  | { type: "background"; daily_budget_usd?: number; triage?: boolean; reviews?: boolean }
  | { type: "background_job"; op?: "cancel"; id: string }
  | { type: "person"; op: "add" | "token" | "admin" | "revoke"; name: string; admin?: boolean }
  | PipelineLessonAction
) &
  Why;
export type AssistantAction = (
  | SettingAction
  | KeyAction
  | FetchSkillsAction
  | PipelineAction
  | SkillAction
  | RetryAction
  | AskChangesAction
  | TryAgainAction
  | MoreAction
) & {
  issues: string[];
};

export type ActionState = "pending" | "applying" | "applied" | "failed";

export interface ChatReply {
  message: string;
  choices: string[];
  actions: AssistantAction[];
  harness: string;
  model?: string | null;
  cost_usd: number;
  repaired?: boolean;
  /** images the harness couldn't see, as a vision model read them */
  transcripts?: { id: string; text: string; by: string; edited: boolean; cached?: boolean }[];
  /** the built-in harness's lookups this turn (chat_harness.py) */
  steps?: string[];
  /** what the built-in harness couldn't handle, recorded as an App report */
  report?: { id: string; class: string; title: string } | null;
}

/** "Looked at: read dev/prompts/plan.md, run r1" under a built-in harness reply. */
export function lookedAt(reply: ChatReply | undefined): string | null {
  const steps = reply?.steps ?? [];
  return steps.length ? `Looked at: ${steps.join(", ")}` : null;
}

export type ChatFile = Pick<FileText, "name" | "text" | "words" | "cut">;

/** The files the action of message `mi` is about: those of the last message before it that has any. */
export function filesFor(messages: ChatMessage[], mi: number): ChatFile[] {
  return messages.slice(0, mi).reverse().find((m) => m.files?.length)?.files ?? [];
}

/** The files to hand on whole, or an error a person can act on. */
function wholeFiles(files: ChatFile[]): ChatFile[] {
  if (!files.length) throw new Error("There is no file in this chat. Attach it, or add it in Start a run.");
  const cut = files.filter((f) => f.cut).map((f) => f.name);
  if (cut.length) throw new Error(`Only the start of ${listWords(cut)} is in this chat. Add the file in Start a run instead, so that nothing is missing.`);
  return files;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  /** image ids (POST /api/assistant/attachments) */
  attachments?: string[];
  /** documents, as the text that was read from them (POST /api/files/text) */
  files?: ChatFile[];
  reply?: ChatReply;
  /** per action index: applied or not, why it failed, what it showed (a dry run's outcome) */
  states?: Record<number, { state: ActionState; error?: string; result?: string; run?: string; list?: string }>;
}

const SECTION_NAME: Record<string, string> = {
  providers: "model source",
  models: "model",
  harnesses: "harness",
  mcp: "MCP server",
};

export function actionTitle(a: AssistantAction): string {
  switch (a.type) {
    case "setting": {
      const off = a.section === "mcp" && a.body.enabled === false;
      return `${off ? "Turn off" : "Set"} ${SECTION_NAME[a.section] ?? a.section} ${a.name}`;
    }
    case "delete_setting":
      return `Delete ${SECTION_NAME[a.section] ?? a.section} ${a.name}${a.with_models ? " and its models" : ""}`;
    case "claude_logout":
      return "Sign Claude Code out";
    case "source_models":
      return `Choose the models of ${a.provider} (${a.models.length})`;
    case "model_visibility":
      return `${a.hidden ? "Hide" : "Show"} ${a.model} ${a.hidden ? "from" : "in"} pickers`;
    case "key":
      return `Set key ${a.name}`;
    case "delete_key":
      return `Delete key ${a.name}`;
    case "chat_uses":
      return `Chat uses ${a.harness}${a.model ? ` / ${a.model}` : ""}`;
    case "chat_vision":
      return `Images are read by ${a.choice === "@auto" ? "the automatic pick" : a.choice === "@claude-code" ? "Claude Code" : a.choice}`;
    case "chat_instructions":
      return "Change the Chat instructions";
    case "teach_step":
      return `Teach step ${a.node} of ${a.pipeline}`;
    case "about_you":
      return "Change what every AI step knows about you";
    case "fetch_skills":
      return "Download the skill library";
    case "skill":
      return `Add your skill ${a.name}`;
    case "delete_skill":
      return `Delete skill ${a.name}`;
    case "install_skills":
      return a.names?.length ? `Install ${a.names.join(", ")} from ${a.source}` : `Install the skills of ${a.source}`;
    case "mcp_import":
      return `Import MCP server${a.items.length === 1 ? "" : "s"} ${a.items.map((i) => i.name || i.id.split(":").pop()).join(", ")}`;
    case "chat_app":
      return { pair: "Link", test: "Send a test to", unlink: "Unlink" }[a.op] + ` ${a.platform}`;
    case "chat_notify":
      return "Change chat notifications";
    case "engine":
      return a.op === "restart"
        ? "Restart the engine"
        : a.op === "reveal"
          ? `Show the ${a.target ?? "data"} folder`
          : a.op === "export_reports"
            ? "Export the app reports"
            : a.path
              ? `Use ${a.path} as the pipelines folder`
              : "Choose the pipelines folder";
    case "auto_backup":
      return a.on ? "Back up every day" : "Stop the daily backup";
    case "backup":
      return "Back up the data folder";
    case "restore_backup":
      return "Restore the data folder from a backup";
    case "setup_fix":
      return `Set the ${a.label ?? a.name} for ${a.pipeline}`;
    case "pipeline":
      return `${a.exists ? "Update" : "Create"} pipeline ${a.path}`;
    case "export":
      return `Export ${a.pipeline}`;
    case "import":
      return "Import a pipeline";
    case "dry_run":
      return `Dry run ${a.pipeline}`;
    case "try_step":
      return `Try the step ${a.node} of ${a.pipeline}`;
    case "restore":
      return `Restore ${a.pipeline} to ${a.commit.slice(0, 8)}`;
    case "duplicate_pipeline":
      return `Make a copy of ${a.pipeline}`;
    case "rename_pipeline":
      return `Rename ${a.pipeline} to ${a.title}`;
    case "delete_pipeline":
      return `Delete pipeline ${a.pipeline}`;
    case "deleted_pipeline":
      return `${a.op === "restore" ? "Restore" : "Delete for good:"} ${a.title ?? a.id}`;
    case "schedule":
      return a.op === "set"
        ? `Run ${a.pipeline} on a schedule`
        : a.op === "clear"
          ? `Turn off the schedule of ${a.pipeline}`
          : `${a.op === "pause" ? "Pause" : "Resume"} the schedule of ${a.pipeline}`;
    case "watch_folder":
      return a.op === "set"
        ? `Start ${a.pipeline} on new files`
        : a.op === "clear"
          ? `Turn off the folder of ${a.pipeline}`
          : `${a.op === "pause" ? "Pause" : "Resume"} the folder of ${a.pipeline}`;
    case "use_template":
      return `Create ${a.name ?? a.template} from a template`;
    case "start_run":
      return `Start ${a.pipeline}`;
    case "run_list":
      return a.rows ? `Run ${a.pipeline} for ${a.rows.length} ${a.rows.length === 1 ? "row" : "rows"}` : `Run ${a.pipeline} for a whole list`;
    case "list":
      return `${{ pause: "Pause", resume: "Go on with", stop: "Stop", retry: "Try the failed rows again:", use: "Use in another pipeline: the results of", again: "Run again:" }[a.op]} ${a.title ?? "the list"}`;
    case "run_message":
      return `Message run ${a.run}`;
    case "retry":
      return `Retry run ${a.run}${a.node ? ` at ${a.node}` : ""}`;
    case "ask_changes":
      return `Ask for changes to run ${a.run}`;
    case "try_again":
      return `Try run ${a.run} again with feedback`;
    case "run_edit": {
      const what = a.runs.length === 1 ? "run" : `${a.runs.length} runs`;
      if (a.title !== undefined) return a.title.trim() ? `Name a run "${a.title.trim()}"` : "Go back to a run's automatic title";
      if (a.archived !== undefined) return a.archived ? `Archive ${what}` : `Bring back ${what} from the archive`;
      return `${a.pinned ? "Pin" : "Unpin"} ${what}`;
    }
    case "run_delete":
      return a.runs.length === 1 ? "Delete a run for good" : `Delete ${a.runs.length} runs for good`;
    case "compare_runs":
      return "Compare two runs";
    case "find_runs":
      return a.search ? `Show runs about "${a.search}"` : "Show these runs";
    case "gate":
      return `${a.decision === "approve" ? "Approve" : "Reject"} ${a.node} in run ${a.run}`;
    case "issue":
      return `Update problem #${a.number}${a.same ? " and its repeats" : ""}`;
    case "incident":
      return a.op === "clear" ? "Delete all crash reports" : a.op === "seen" ? `Mark crash report ${a.id} seen` : `Delete crash report ${a.id}`;
    case "budget":
      return a.monthly_usd == null ? "Remove the monthly budget" : `Set the monthly budget to $${a.monthly_usd}`;
    case "triage":
      return `Find the cause: run ${a.run}${a.node ? ` at ${a.node}` : ""}`;
    case "lesson":
      return "Add a lesson to the Chat instructions";
    case "report_issue":
      return "Report it on GitHub";
    case "github":
      return a.op === "login" ? "Sign in with GitHub" : a.op === "test" ? "Test the GitHub setup" : `Report to GitHub repo ${a.repo ?? "(unchanged)"}`;
    case "review":
      return `Review run ${a.run}`;
    case "probe":
      return `Probe proposal ${a.index} of review ${a.review}`;
    case "pipeline_lesson":
      return `Add a lesson for ${a.node} to ${a.pipeline}`;
    case "conversation":
      return `${a.op === "archive" ? "Archive" : "Unarchive"} the conversation ${a.id}`;
    case "feedback":
      return `Rate ${a.node ? `${a.node} of ` : ""}run ${a.run} ${a.rating === "up" ? "good" : a.rating === "down" ? "not good" : "(withdraw)"}`;
    case "run_report":
      return `Open the report of run ${a.run}`;
    case "background":
      return a.daily_budget_usd !== undefined
        ? `Set the background AI budget to $${a.daily_budget_usd} a day`
        : "Change background AI settings";
    case "background_job":
      return `Cancel background job ${a.id}`;
    case "telemetry":
      return a.op === "test" ? "Test telemetry" : a.enabled === undefined ? "Change telemetry settings" : `Turn telemetry ${a.enabled ? "on" : "off"}`;
    case "person":
      return a.op === "add"
        ? `Add ${a.name}${a.admin ? " as an admin" : ""}`
        : a.op === "token"
          ? `Issue a new token for ${a.name}`
          : a.op === "admin"
            ? `${a.admin ? "Make" : "Unmake"} ${a.name} admin`
            : `Revoke ${a.name}`;
  }
}

/** The card's detail lines (what applying it would do). */
export function actionDetails(a: AssistantAction): string[] {
  const json = (v: unknown) => JSON.stringify(v);
  switch (a.type) {
    case "setting":
      return settingLines(a.body);
    case "source_models":
      return a.models;
    case "auto_backup":
      return a.on ? [...(a.folder ? [`into ${a.folder}`] : []), "keeps the last 7; no API keys in them"] : [];
    case "restore_backup":
      return [
        "replaces everything in the data folder with the backup",
        "your current data is kept as a safety copy next to the data folder",
        "the engine restarts; runs going now stop and stay in the safety copy",
      ];
    case "setup_fix":
      return [
        ...(a.secret === false && a.value ? [`${a.label ?? a.name}: ${a.value}`] : []),
        "saved on this computer in the secrets file",
      ];
    case "teach_step":
      return [`new rule: ${a.rule}`, "it is added to the step's instructions and counts from the next run on"];
    case "chat_instructions":
    case "about_you":
      return a.text.trimEnd() ? a.text.trimEnd().split("\n") : ["(empty)"];
    case "chat_notify":
      return (["gates", "failures", "done", "questions", "reviews"] as const)
        .filter((k) => a[k] !== undefined)
        .map((k) => `${k}: ${a[k] ? "on" : "off"}`);
    case "mcp_import":
      return a.items.map((i) => (i.name ? `${i.id} as ${i.name}` : i.id));
    case "start_run":
      if (a.files) return ["opens Start a run with the text of your files; nothing runs until you press Start"];
      if (a.text !== undefined) return [`"${a.text}"`];
      return a.payload !== undefined ? [`payload ${json(a.payload)}`] : [];
    case "run_message":
      return [`"${a.text}"`];
    case "try_step":
      return [
        "one real call to your AI model; no run is recorded",
        ...Object.entries(a.inputs ?? {}).map(([k, v]) => `${k}: ${typeof v === "string" ? v : json(v)}`),
      ];
    case "dry_run":
      return a.payload !== undefined ? [`payload ${json(a.payload)}`] : [];
    case "run_edit":
      return [
        ...a.runs.map((id) => `run ${id}`),
        ...(a.title !== undefined && a.pinned !== undefined ? [a.pinned ? "also pinned" : "also unpinned"] : []),
        ...(a.archived ? ["hidden from the Runs list; nothing is deleted"] : []),
      ];
    case "run_delete":
      return [...a.runs.map((id) => `run ${id}`), "input, results, notes and messages are removed; this can't be undone"];
    case "ask_changes":
      return [`change: ${a.feedback}`, "if the run waits for approval, that approval is rejected; a new run makes the changes", a.fresh ? "every step is done again" : "earlier steps keep their results where they can"];
    case "gate":
      return [
        ...(a.comment ? [`comment: ${a.comment}`] : []),
        ...Object.entries(a.edits ?? {}).map(([k, v]) => `${k} corrected to: ${typeof v === "string" ? v : JSON.stringify(v)}`),
      ];
    case "issue":
      return [...(a.status ? [`status: ${a.status}`] : []), ...(a.note ? [`note: ${a.note}`] : [])];
    case "import":
      return [
        ...(a.folder ? [`into folder ${a.folder}`] : []),
        ...(a.overwrite ? ["replaces a folder of the same name"] : []),
        ...(a.apply_settings ? ["also adds the settings it brings"] : []),
      ];
    case "restore":
      return ["writes that version back (the current one stays in the history)"];
    case "delete_pipeline":
      return ["it goes to Recently deleted on the Pipelines page, where you can restore it"];
    case "deleted_pipeline":
      return a.op === "restore" ? ["puts it back where it was; a schedule or folder it had starts it again"] : ["its files are removed; this can't be undone"];
    case "run_list": {
      if (a.files) return ["opens Run a list with one run for each of your files; nothing runs until you press Start"];
      if (!a.rows) return ["opens the page where you paste your rows or add a file; nothing runs until you press Start"];
      const words = (r: Record<string, unknown>) => Object.entries(r).map(([k, v]) => `${k}: ${typeof v === "string" ? v : json(v)}`).join(", ");
      const shown = a.rows.slice(0, 5).map((r, i) => `${i + 1}. ${words(r)}`);
      return [
        ...shown,
        ...(a.rows.length > 5 ? [`and ${a.rows.length - 5} more`] : []),
        ...(a.shared && Object.keys(a.shared).length ? [`the same for every row: ${words(a.shared)}`] : []),
        "one run per row, three at a time; each uses your AI provider",
      ];
    }
    case "list":
      if (a.op === "stop") return ["rows that haven't started never will; this can't be undone"];
      if (a.op === "pause") return ["runs that have started finish"];
      if (a.op === "again") return ["opens Run a list with the same rows and answers; nothing starts by itself"];
      if (a.op === "use") return ["opens Start a run with every finished result filled in; nothing starts by itself"];
      return [];
    case "schedule":
      if (a.op === "clear") return ["its times and what its runs work on are removed; you start it by hand"];
      if (a.op === "pause") return ["nothing starts until you resume it"];
      if (a.op === "resume") return ["times that passed while it was paused don't run"];
      return [
        a.sentence ?? `custom timing: ${a.cron}`,
        ...Object.entries(a.input ?? {}).map(([k, v]) => `${k}: ${typeof v === "string" ? v : json(v)}`),
        ...(a.catchup ? [`if Agentline was closed: ${CATCHUP_LABELS[a.catchup].toLowerCase()}`] : []),
        ...(a.replace ? ["replaces how it starts now"] : []),
        "runs start only while Agentline is open on this computer",
      ];
    case "watch_folder":
      if (a.op === "clear") return ["it starts only when you start it; the folder and its files stay"];
      if (a.op === "pause") return ["files that arrive while it's paused are left alone"];
      if (a.op === "resume") return ["only files that arrive from now on start runs"];
      return [
        `each new file in ${a.folder} starts a run; files already there don't`,
        ...(a.into ? [`the file's text goes into ${a.into}`] : []),
        ...Object.entries(a.input ?? {}).map(([k, v]) => `${k}: ${typeof v === "string" ? v : json(v)}`),
        ...(a.replace ? ["replaces how it starts now"] : []),
        "the files' text goes to your AI provider",
      ];
    case "use_template":
      return a.example ? ["then opens Start a run with an example filled in; nothing runs until you press Start"] : [];
    case "install_skills":
      return ["downloads them from GitHub; skills are instructions your agents follow"];
    case "lesson":
      return [`- ${a.text}`];
    case "report_issue":
      return ["creates an issue in the repo set under [report] (once)"];
    case "github":
      return (a.op ?? "save") === "save" && a.auto !== undefined ? [`create issues automatically: ${a.auto ? "on" : "off"}`] : [];
    case "pipeline_lesson":
      return [
        `when: ${a.cue}`,
        `lesson: ${a.lesson}`,
        ...(a.component ? [`component: ${a.component}`] : []),
        ...(a.confidence ? [`confidence: ${a.confidence}`] : []),
        "goes to the pipeline's lesson library, read by later reviews and the Chat",
      ];
    case "review":
      return ["asks the Chat's model about the whole run; counts against the run's budget"];
    case "probe":
      return ["replays the node with the edit on the run's inputs and compares; counts against the run's budget"];
    case "feedback":
      return [
        ...(a.comment ? [`comment: ${a.comment}`] : []),
        ...(a.rating === "down" || a.comment ? ["the run gets reviewed with this feedback"] : []),
      ];
    case "telemetry":
      return [
        ...(a.endpoint ? [`collector: ${a.endpoint}`] : []),
        ...(a.headers_secret ? [`headers from the secret ${a.headers_secret}`] : []),
        ...(a.enabled ? ["finished runs are sent there: ids, statuses, times, costs and tokens; never prompts, outputs or comments"] : []),
      ];
    case "background":
      return [
        ...(a.daily_budget_usd === 0 ? ["paid background AI stops: automatic triage, reviews, probes and the advisor are skipped"] : []),
        ...(a.triage !== undefined ? [`look into every failure: ${a.triage ? "on" : "off"}`] : []),
        ...(a.reviews !== undefined ? [`automatic run reviews ${a.reviews ? "on" : "off"}`] : []),
      ];
    case "background_job":
      return ["the job stops; its triage, review or probe shows it was cancelled"];
    case "person":
      return a.op === "add" || a.op === "token"
        ? ["the token is shown here once, in a popup; it never goes to the Chat"]
        : a.op === "revoke"
          ? ["their token stops working at once"]
          : [];
    default:
      return [];
  }
}

/** Actions "Apply all" leaves for their own click: they need input (a key value, a file), act
 * on something outside (a gate, the engine, a download) or delete something. */
const OWN_CLICK = new Set([
  "key",
  "person",
  "import",
  "export",
  "engine",
  "auto_backup",
  "backup",
  "restore_backup",
  "setup_fix",
  "gate",
  "ask_changes",
  "delete_setting",
  "claude_logout",
  "delete_key",
  "delete_skill",
  "install_skills",
  "incident",
  "restore",
  "try_step",
  "delete_pipeline",
  "deleted_pipeline",
  "run_delete",
  "schedule",
  "watch_folder",
  "chat_app",
  "start_run",
  "run_list",
  "list",
  "run_message",
  "triage",
  "report_issue",
  "github",
  "review",
  "probe",
  "telemetry",
  "background",
  "background_job",
]);
export function needsOwnClick(a: AssistantAction): boolean {
  if (a.type === "use_template") return a.example === true; // it leaves the page for Start a run
  return OWN_CLICK.has(a.type);
}

/** What applying needs from the user on the card: a key's value, or a .zip to import. */
export function cardInput(a: AssistantAction): "secret" | "file" | "path" | "text" | null {
  if (a.type === "engine" && a.op === "choose_folder" && !a.path && !isMacApp()) return "path";
  if (a.type === "auto_backup" && a.on && !a.folder) return "path";
  if (a.type === "restore_backup") return "file";
  if (a.type === "setup_fix") return a.secret === false ? (a.value ? null : "text") : "secret";
  return a.type === "key" ? "secret" : a.type === "import" ? "file" : null;
}

/** The API calls applying needs (a subset of `api`, so tests can pass fakes). */
export interface ApplyDeps {
  putSetting(section: SettingAction["section"], name: string, body: Record<string, unknown>): Promise<unknown>;
  deleteSetting(section: SettingAction["section"], name: string, withModels?: boolean): Promise<unknown>;
  claudeLogout(provider: string): Promise<unknown>;
  chooseModels(provider: string, models: string[]): Promise<{ note?: string }>;
  modelVisibility(name: string, hidden: boolean): Promise<unknown>;
  putSecret(name: string, value: string): Promise<unknown>;
  deleteSecret(name: string): Promise<unknown>;
  setupChoice(harness: string, model?: string): Promise<unknown>;
  setVision(choice: string): Promise<unknown>;
  putAboutYou(text: string): Promise<unknown>;
  teachStep(pipeline: string, node: string, rule: string): Promise<{ added: boolean }>;
  putChatInstructions(text: string): Promise<unknown>;
  fetchSkills(): Promise<unknown>;
  putSkill(name: string, description: string, body: string): Promise<unknown>;
  deleteSkill(name: string): Promise<unknown>;
  installSkills(source: string, names?: string[]): Promise<{ result: { installed: string[] } }>;
  importMcp(items: { id: string; name?: string }[]): Promise<{ imported: string[]; keys_set: string[] }>;
  chatPair(platform: string): Promise<{ code?: string; link?: string | null }>;
  chatTest(platform: string): Promise<unknown>;
  chatUnlink(platform: string): Promise<unknown>;
  chatNotify(prefs: Record<string, boolean>): Promise<unknown>;
  native(action: string, args?: Record<string, unknown>): Promise<{ path?: string; pipelinesDir?: string; configPath?: string }>;
  /** true inside the Mac app: engine ops go through the native bridge */
  macApp(): boolean;
  restartEngine(): Promise<unknown>;
  setPipelinesDir(path: string): Promise<{ pipelines_dir: string; note: string | null; seeded: boolean }>;
  reveal(where: { target: "data" | "pipelines" | "config" }): Promise<unknown>;
  exportReports(): Promise<unknown>;
  /** Settings > General > Back up now: the data folder as a .zip, saved like any download */
  setDailyBackup(on: boolean, folder?: string): Promise<{ folder: string | null }>;
  backup(): Promise<{ filename: string; notes?: string }>;
  /** Restore from backup: stage the .zip, the engine restarts and restores it */
  restoreBackup?(file: Blob): Promise<{ result: string }>;
  /** what a loaded pipeline still needs (GET /runs/start-info), after a setup_fix */
  startInfo?(pipeline: string): Promise<{ setup?: { status: string; issues: unknown[] } }>;
  incidentSeen(id: string): Promise<unknown>;
  assistantApply(path: string, yaml: string, files: Record<string, string>): Promise<{ name: string }>;
  exportPipeline(name: string): Promise<{ filename: string }>;
  importPipeline(file: Blob, opts: { folder?: string; overwrite?: boolean; applySettings?: boolean }): Promise<{ name: string; issues: unknown[]; applied: string[] }>;
  /** one AI step, once, with its saved instructions; `inputs` over what the newest run had */
  tryStep(pipeline: string, node: string, inputs: Record<string, unknown>): Promise<StepTrial>;
  dryRun(body: { name: string; payload?: unknown; routes?: Record<string, string[]> }): Promise<{ status: string; error: string | null; nodes: { node: string; status: string }[] }>;
  historyRestore(name: string, commit: string): Promise<unknown>;
  duplicatePipeline(name: string, title?: string): Promise<{ name: string; title: string; automatic: boolean }>;
  renamePipeline(name: string, title: string): Promise<void>;
  deletePipeline(name: string): Promise<{ deleted: string; removed: string }>;
  restorePipeline(id: string): Promise<unknown>;
  purgePipeline(id: string): Promise<unknown>;
  /** phase 82 (default: lib/schedules.ts's client) */
  schedules?: Pick<typeof schedulesApi, "get" | "set" | "pause" | "resume" | "clear">;
  /** phase 95 (default: lib/watches.ts's client) */
  watches?: Pick<typeof watchesApi, "set" | "pause" | "resume" | "clear">;
  createFromTemplate(template: string, name: string): Promise<{ name: string }>;
  /** opens Start a run with the pipeline's own example filled in */
  tryWithExample(pipeline: string): void;
  startRun(pipeline: string, payload: unknown, text?: string): Promise<{ run_id: string }>;
  startList(body: ListBody, title: string): Promise<{ id: string }>;
  /** files attached in the conversation this action belongs to */
  chatFiles(): ChatFile[];
  openWithFiles(pipeline: string, files: ChatFile[], payload?: unknown): void;
  handOnList(id: string): Promise<unknown>;
  openListAgain(id: string): Promise<unknown>;
  listDo(id: string, op: "pause" | "resume" | "stop" | "retry"): Promise<unknown>;
  /** opens Run a list with the pipeline picked */
  openNewList(pipeline: string, files?: ChatFile[]): void;
  sendRunMessage(run: string, text: string): Promise<unknown>;
  retryRun(id: string, node?: string): Promise<{ retried: number }>;
  askChanges(id: string, feedback: string, node?: string, fresh?: boolean): Promise<{ run_id: string }>;
  tryAgain(id: string, feedback?: string): Promise<{ run_id: string; feedback: string }>;
  editRun(id: string, body: { title?: string; pinned?: boolean; archived?: boolean }): Promise<unknown>;
  deleteRuns(ids: string[]): Promise<{ deleted: string[]; skipped: { id: string; reason: string }[] }>;
  archiveRuns(ids: string[], archived: boolean): Promise<{ changed: string[]; skipped: { id: string; reason: string }[] }>;
  openRuns(filter: RunFilter): void;
  openCompare(a: string, b: string): void;
  approve(run: string, node: string, comment: string, edits?: Record<string, { value: unknown }>): Promise<unknown>;
  reject(run: string, node: string, comment: string): Promise<unknown>;
  updateIssue(n: number, body: { status?: string; note?: string; same?: boolean }): Promise<unknown>;
  deleteIncident(id: string): Promise<unknown>;
  clearIncidents(): Promise<unknown>;
  setBudget(usd: number | null): Promise<unknown>;
  addLesson(text: string): Promise<unknown>;
  triageRun(run: string, node?: string): Promise<TriageRecord>;
  triageGithub(id: string): Promise<TriageRecord>;
  githubSave(body: { repo?: string; auto?: boolean }): Promise<unknown>;
  githubLogin(): Promise<{ state: string; code: string | null; url: string | null; error: string | null }>;
  githubTest(): Promise<{ ok: boolean; repo?: string; error: string | null }>;
  reviewRun(run: string): Promise<ReviewRecord>;
  reviewProbe(id: string, index: number): Promise<Probe>;
  lessonAdd(pipeline: string, body: Partial<Lesson> & { cue: string; lesson: string; node: string }): Promise<Lesson>;
  archiveConversation(id: string, archived: boolean): Promise<unknown>;
  // phase 58 (default: lib/feedback.ts's client)
  rate?(run: string, rating: Rating, comment?: string, node?: string | null): Promise<unknown>;
  setTelemetry?(body: Partial<Pick<TelemetryStatus, "enabled" | "endpoint" | "service_name" | "headers_secret">>): Promise<TelemetryStatus>;
  testTelemetry?(): Promise<{ ok: boolean; error?: string; status?: number }>;
  // phase 65 (default: lib/jobs.ts's client)
  setBackground?(body: BackgroundChange): Promise<BackgroundSettings>;
  cancelJob?(id: string): Promise<{ job: BackgroundJob }>;
  openReport?(run: string, format: ReportFormat): void;
  addPerson(name: string, admin: boolean): Promise<{ person: Person; token: string }>;
  reissuePerson(name: string): Promise<{ person: Person; token: string }>;
  setPersonAdmin(name: string, admin: boolean): Promise<unknown>;
  revokePerson(name: string): Promise<unknown>;
}

export interface Applied {
  /** shown on the card after applying */
  result?: string;
  /** what the rest of the UI should reload */
  changed?: "settings" | "pipelines";
  /** a pipeline written or restored: the editor reloads it */
  pipeline?: string;
  /** a list started or changed: link to it */
  list?: string;
  /** a run started: link to it */
  run?: string;
  /** a triage ran: the Chat shows it as its own card */
  triage?: TriageRecord;
  /** a review ran: the Chat shows it as its own card */
  review?: ReviewRecord;
  /** a conversation was archived or unarchived: History reloads */
  conversations?: boolean;
  /** a person's new token: shown once in a popup, never kept on the card or in history */
  issuedToken?: { name: string; token: string };
}

/** Apply one proposal through the same API the GUI page uses. `input` is what the card
 * collected: a key's value (sent to /api/secrets only, never to the model) or a file. */
/** A pipeline from a template. Without a name of its own it takes the template's, or the next
 * free one (name-2, name-3…). */
async function createNamed(deps: ApplyDeps, template: string, name?: string): Promise<string> {
  for (let i = 1; ; i++) {
    try {
      return (await deps.createFromTemplate(template, name ?? (i > 1 ? `${template}-${i}` : template))).name;
    } catch (e) {
      if (name || i >= 20 || (e as { status?: number }).status !== 409) throw e;
    }
  }
}

export async function applyAction(a: AssistantAction, deps: ApplyDeps, input: { value?: string; file?: Blob } = {}): Promise<Applied> {
  switch (a.type) {
    case "setting":
      await deps.putSetting(a.section, a.name, a.body);
      return { changed: "settings" };
    case "delete_setting":
      await deps.deleteSetting(a.section, a.name, a.with_models === true);
      return { changed: "settings" };
    case "claude_logout":
      await deps.claudeLogout(a.provider);
      return { changed: "settings", result: "Signed out. Run `claude auth login` in Terminal to sign in again." };
    case "source_models": {
      const r = await deps.chooseModels(a.provider, a.models);
      return { changed: "settings", result: r.note };
    }
    case "model_visibility":
      await deps.modelVisibility(a.model, a.hidden);
      return { changed: "settings" };
    case "key":
      if (!input.value) throw new Error("type the key's value first");
      await deps.putSecret(a.name, input.value);
      return { changed: "settings" };
    case "delete_key":
      await deps.deleteSecret(a.name);
      return { changed: "settings" };
    case "chat_uses":
      await deps.setupChoice(a.harness, a.model ?? undefined);
      return { changed: "settings" };
    case "chat_vision":
      await deps.setVision(a.choice);
      return { changed: "settings" };
    case "teach_step": {
      const r = await deps.teachStep(a.pipeline, a.node, a.rule);
      return { changed: "pipelines", result: r.added ? "Added to the step's instructions" : "The step already has this rule" };
    }
    case "about_you":
      await deps.putAboutYou(a.text);
      return { changed: "settings", result: "AI steps use it from now on" };
    case "chat_instructions":
      await deps.putChatInstructions(a.text);
      return { changed: "settings", result: "Used from the next message on" };
    case "fetch_skills":
      await deps.fetchSkills();
      return { changed: "settings" };
    case "skill":
      await deps.putSkill(a.name, a.description ?? "", a.body);
      return { changed: "settings" };
    case "delete_skill":
      await deps.deleteSkill(a.name);
      return { changed: "settings" };
    case "install_skills": {
      const r = await deps.installSkills(a.source, a.names);
      return { changed: "settings", result: `Installed ${r.result.installed.join(", ")}` };
    }
    case "mcp_import": {
      const r = await deps.importMcp(a.items);
      const keys = r.keys_set.length ? `; keys saved: ${r.keys_set.join(", ")}` : "";
      return { changed: "settings", result: `Imported ${r.imported.join(", ")}${keys}` };
    }
    case "chat_app":
      if (a.op === "pair") {
        const r = await deps.chatPair(a.platform);
        return { result: r.link ? `Open ${r.link} and press Start` : `Send this code to the bot: ${r.code ?? "?"}` };
      }
      if (a.op === "test") {
        await deps.chatTest(a.platform);
        return { result: "Test message sent" };
      }
      await deps.chatUnlink(a.platform);
      return {};
    case "chat_notify": {
      const prefs: Record<string, boolean> = {};
      for (const k of ["gates", "failures", "done", "questions", "reviews"] as const) if (typeof a[k] === "boolean") prefs[k] = a[k] as boolean;
      await deps.chatNotify(prefs);
      return {};
    }
    case "engine": {
      if (a.op === "restart") {
        await (deps.macApp() ? deps.native("engine.restart") : deps.restartEngine());
        return { result: "Restarting the engine" };
      }
      if (a.op === "export_reports") {
        await (deps.macApp() ? deps.native("problems.export") : deps.exportReports());
        return { result: "Exported the app reports" };
      }
      if (a.op === "reveal") {
        const target = a.target ?? "data";
        if (!deps.macApp()) await deps.reveal({ target });
        else if (target === "data") await deps.native("finder.dataFolder");
        else {
          const info = await deps.native("app.info");
          await deps.native("finder.reveal", { path: target === "pipelines" ? info.pipelinesDir : info.configPath });
        }
        return {};
      }
      if (deps.macApp()) {
        const r = await deps.native("folder.choose");
        return { result: r.path ? `Takes effect when the engine restarts: ${r.path}` : "No folder chosen" };
      }
      const path = (a.path ?? input.value ?? "").trim();
      if (!path) throw new Error("give the folder's full path");
      const r = await deps.setPipelinesDir(path);
      return { changed: "pipelines", result: [`Pipelines folder: ${r.pipelines_dir}`, r.note].filter(Boolean).join(". ") };
    }
    case "restore_backup": {
      if (!input.file) throw new Error("choose the backup .zip first");
      if (!deps.restoreBackup) throw new Error("restore isn't available here");
      const r = await deps.restoreBackup(input.file);
      return { result: r.result };
    }
    case "setup_fix": {
      const value = (a.secret === false && a.value ? a.value : input.value ?? "").trim();
      if (!value) throw new Error(`type the ${a.label ?? a.name} first`);
      await deps.putSecret(a.name, value);
      let left: number | null = null;
      if (deps.startInfo) {
        const info = await deps.startInfo(a.pipeline).catch(() => null);
        left = info?.setup?.status === "needs_setup" ? info.setup.issues.length : info ? 0 : null;
      }
      const tail = left === null ? "" : left === 0 ? ` ${a.pipeline} is ready to run.` : ` ${a.pipeline} still needs ${left} thing${left === 1 ? "" : "s"}.`;
      return { changed: "settings", result: `Saved the ${a.label ?? a.name}.${tail}` };
    }
    case "auto_backup": {
      const r = await deps.setDailyBackup(a.on, a.on ? (a.folder ?? input.value ?? "").trim() || undefined : undefined);
      return { changed: "settings", result: a.on ? `Backs up every day into ${r.folder}` : "No more daily backups. The ones that were made stay." };
    }
    case "backup": {
      const r = await deps.backup();
      return { result: [`Saved ${r.filename} (no API keys in it)`, r.notes].filter(Boolean).join(". ") };
    }
    case "pipeline": {
      const r = await deps.assistantApply(a.path, a.yaml, a.files ?? {});
      return { changed: "pipelines", pipeline: r.name };
    }
    case "export": {
      const r = await deps.exportPipeline(a.pipeline);
      return { result: `Saved ${r.filename}` };
    }
    case "import": {
      if (!input.file) throw new Error("choose the .zip to import first");
      const r = await deps.importPipeline(input.file, { folder: a.folder, overwrite: a.overwrite, applySettings: a.apply_settings });
      const applied = r.applied.length ? `; settings added: ${r.applied.join(", ")}` : "";
      return { changed: "pipelines", pipeline: r.name, result: `Imported ${r.name}${r.issues.length ? ` (${r.issues.length} issues to fix)` : ""}${applied}` };
    }
    case "dry_run": {
      const r = await deps.dryRun({ name: a.pipeline, payload: a.payload, routes: a.routes });
      return { result: dryRunSummary(r) };
    }
    case "try_step":
      return { result: trialSummary(await deps.tryStep(a.pipeline, a.node, a.inputs ?? {})) };
    case "restore":
      await deps.historyRestore(a.pipeline, a.commit);
      return { changed: "pipelines", pipeline: a.pipeline };
    case "use_template": {
      const made = await createNamed(deps, a.template, a.name);
      const flow = made.split("/")[0];
      if (!a.example) return { changed: "pipelines", pipeline: made, result: `Created ${flow}` };
      deps.tryWithExample(flow); // goes to Start a run, so the editor isn't opened too
      return { changed: "pipelines", result: `Created ${flow}. Start a run is open with an example in it.` };
    }
    case "duplicate_pipeline": {
      const r = await deps.duplicatePipeline(a.pipeline, a.title);
      return { changed: "pipelines", pipeline: r.name, result: `Created ${r.title}${r.automatic ? ". It doesn't start by itself." : ""}` };
    }
    case "rename_pipeline":
      await deps.renamePipeline(a.pipeline, a.title);
      return { changed: "pipelines", pipeline: a.pipeline, result: `Renamed to ${a.title}` };
    case "delete_pipeline": {
      const r = await deps.deletePipeline(a.pipeline);
      return { changed: "pipelines", result: `Deleted ${r.removed}` };
    }
    case "deleted_pipeline": {
      await (a.op === "restore" ? deps.restorePipeline(a.id) : deps.purgePipeline(a.id));
      return { changed: "pipelines", result: a.op === "restore" ? "Restored" : "Deleted for good" };
    }
    case "schedule": {
      const s = deps.schedules ?? schedulesApi;
      if (a.op !== "set") {
        await s[a.op](a.pipeline);
        const result = { pause: "Paused", resume: "Resumed", clear: "Turned off" }[a.op];
        return { changed: "pipelines", result };
      }
      const body: ScheduleBody = { cron: a.cron ?? "" };
      if (a.timezone) body.timezone = a.timezone;
      else if (!(await s.get(a.pipeline)).schedule) body.timezone = browserZone(); // new: the user's own
      if (a.input) body.input = a.input;
      if (a.catchup) body.catchup = a.catchup;
      if (a.replace) body.replace = true;
      const r = await s.set(a.pipeline, body);
      return { changed: "pipelines", result: r.schedule?.sentence ?? "Scheduled" };
    }
    case "watch_folder": {
      const w = deps.watches ?? watchesApi;
      if (a.op !== "set") {
        await w[a.op](a.pipeline);
        return { changed: "pipelines", result: { pause: "Paused", resume: "Resumed", clear: "Turned off" }[a.op] };
      }
      const body: WatchBody = { folder: a.folder ?? "" };
      if (a.into) body.into = a.into;
      if (a.input) body.input = a.input;
      if (a.replace) body.replace = true;
      const r = await w.set(a.pipeline, body);
      return { changed: "pipelines", result: `Watching ${r.watch?.folder ?? a.folder}` };
    }
    case "start_run": {
      if (a.files) {
        deps.openWithFiles(a.pipeline, wholeFiles(deps.chatFiles()), a.payload);
        return { result: "Start a run is open with your files" };
      }
      const r =
        a.text !== undefined
          ? await deps.startRun(a.pipeline, a.payload ?? {}, a.text)
          : await deps.startRun(a.pipeline, a.payload ?? {});
      return { run: r.run_id, result: `Started run ${r.run_id}` };
    }
    case "run_list": {
      if (a.files) {
        deps.openNewList(a.pipeline, wholeFiles(deps.chatFiles()));
        return { result: "Opened Run a list with your files" };
      }
      if (!a.rows) {
        deps.openNewList(a.pipeline);
        return { result: "Opened Run a list" };
      }
      const r = await deps.startList(listFromRows(a.pipeline, a.rows, a.shared), a.title ?? "");
      return { result: "Started", list: r.id };
    }
    case "list":
      if (a.op === "again") {
        await deps.openListAgain(a.list);
        return { result: "Run a list is open with the same rows", list: a.list };
      }
      if (a.op === "use") {
        await deps.handOnList(a.list);
        return { result: "Start a run is open with the results", list: a.list };
      }
      await deps.listDo(a.list, a.op);
      return { result: { pause: "Paused", resume: "Going on", stop: "Stopped", retry: "Trying the failed rows again" }[a.op], list: a.list };
    case "run_message":
      await deps.sendRunMessage(a.run, a.text);
      return { run: a.run, result: "Sent" };
    case "retry": {
      const r = await deps.retryRun(a.run, a.node);
      return { run: a.run, result: `Retried ${r.retried} step${r.retried === 1 ? "" : "s"}` };
    }
    case "ask_changes": {
      const r = await (a.fresh ? deps.askChanges(a.run, a.feedback, undefined, true) : deps.askChanges(a.run, a.feedback));
      return { run: r.run_id, result: "A new run is making the changes" };
    }
    case "try_again": {
      const r = await deps.tryAgain(a.run, a.feedback);
      return { run: r.run_id, result: `Started a new run with the feedback: ${r.feedback}` };
    }
    case "run_delete": {
      const got = await deps.deleteRuns(a.runs);
      if (!got.deleted.length) throw new Error(got.skipped[0].reason);
      return { result: deletedWords(got.deleted.length, got.skipped) };
    }
    case "run_edit": {
      const { runs, title, pinned, archived } = a;
      let skipped: { reason: string }[] = [];
      if (title !== undefined || pinned !== undefined)
        for (const id of runs) await deps.editRun(id, { ...(title !== undefined ? { title } : {}), ...(pinned !== undefined ? { pinned } : {}) });
      if (archived !== undefined) skipped = (await deps.archiveRuns(runs, archived)).skipped;
      if (skipped.length === runs.length) throw new Error(skipped[0].reason);
      return {
        ...(runs.length === 1 ? { run: runs[0] } : {}),
        result: skipped.length ? `Done, except ${skipped.length}: ${skipped[0].reason}` : "Done",
      };
    }
    case "compare_runs":
      deps.openCompare(a.runs[0], a.runs[1]);
      return { result: "Opened the comparison" };
    case "find_runs":
      deps.openRuns({ q: a.search ?? "", show: a.show ?? "", pipeline: a.pipeline ?? "" });
      return { result: "Opened the Runs list" };
    case "gate":
      if (a.decision === "reject") await deps.reject(a.run, a.node, a.comment ?? "");
      else if (a.edits) await deps.approve(a.run, a.node, a.comment ?? "", Object.fromEntries(Object.entries(a.edits).map(([k, value]) => [k, { value }])));
      else await deps.approve(a.run, a.node, a.comment ?? "");
      return { run: a.run };
    case "issue":
      await deps.updateIssue(a.number, { ...(a.status ? { status: a.status } : {}), ...(a.note ? { note: a.note } : {}), ...(a.same ? { same: true } : {}) });
      return {};
    case "incident":
      if (a.op === "clear") await deps.clearIncidents();
      else if (a.op === "seen") await deps.incidentSeen(a.id ?? "");
      else await deps.deleteIncident(a.id ?? "");
      return {};
    case "budget":
      await deps.setBudget(a.monthly_usd);
      return {};
    case "triage": {
      const r = await deps.triageRun(a.run, a.node);
      const what = r.verdict ? `${VERDICT_LABEL[r.verdict]}: ${r.summary}` : `${r.status}${r.error ? `: ${r.error}` : ""}`;
      return { run: a.run, triage: r, result: what };
    }
    case "lesson":
      await deps.addLesson(a.text);
      return { changed: "settings", result: "Added to the Chat instructions" };
    case "report_issue": {
      const r = await deps.triageGithub(a.triage);
      return { result: r.github?.url ? `Reported: ${r.github.url}` : "Reported" };
    }
    case "github": {
      if (a.op === "login") {
        const r = await deps.githubLogin();
        if (r.error) throw new Error(r.error);
        return { result: r.code ? `Enter code ${r.code} at ${r.url ?? "https://github.com/login/device"} (Settings > General shows when it's done)` : r.state };
      }
      if (a.op === "test") {
        const r = await deps.githubTest();
        if (!r.ok) throw new Error(r.error ?? "the test failed");
        return { result: `Can open issues in ${r.repo}` };
      }
      await deps.githubSave({ ...(a.repo ? { repo: a.repo } : {}), ...(a.auto !== undefined ? { auto: a.auto } : {}) });
      return { changed: "settings", result: a.repo ? `Reports go to ${a.repo}` : "Saved" };
    }
    case "review": {
      const r = await deps.reviewRun(a.run);
      return { run: a.run, review: r, result: r.status === "done" ? r.summary || "Reviewed" : `${r.status}${r.error ? `: ${r.error}` : ""}` };
    }
    case "probe": {
      const p = await deps.reviewProbe(a.review, a.index);
      const what = p.status === "done" ? `${p.verdict ?? "same"} than the original (1 run)` : `${p.status}${p.error ? `: ${p.error}` : ""}`;
      return { result: `Probe: ${what}` };
    }
    case "pipeline_lesson": {
      const { type: _type, pipeline, issues: _issues, why: _why, ...body } = a;
      const x = await deps.lessonAdd(pipeline, body);
      return { changed: "pipelines", result: `Lesson L${x.id} is in the pipeline's lesson library` };
    }
    case "conversation":
      await deps.archiveConversation(a.id, a.op === "archive");
      return { conversations: true, result: a.op === "archive" ? "Archived (History > Archived)" : "Back in History" };
    case "feedback":
      await (deps.rate ?? feedbackApi.rate)(a.run, a.rating, a.comment ?? "", a.node ?? null);
      return { run: a.run, result: a.rating === "down" || a.comment ? "Recorded; the run review will read it" : "Recorded" };
    case "run_report":
      (deps.openReport ?? openReportPage)(a.run, a.format ?? "md");
      return { run: a.run, result: "Opened in the Run view" };
    case "telemetry": {
      if (a.op === "test") {
        const r = await (deps.testTelemetry ?? feedbackApi.testTelemetry)();
        if (!r.ok) throw new Error(r.error ?? "the collector didn't answer");
        return { result: "The collector answered" };
      }
      const body = Object.fromEntries(
        (["enabled", "endpoint", "service_name", "headers_secret"] as const).filter((k) => a[k] !== undefined).map((k) => [k, a[k]]),
      );
      const r = await (deps.setTelemetry ?? feedbackApi.setTelemetry)(body);
      return { changed: "settings", result: r.enabled ? `Telemetry on: ${r.endpoint}` : "Telemetry off" };
    }
    case "background": {
      const body: BackgroundChange = {};
      if (a.daily_budget_usd !== undefined) body.daily_budget_usd = a.daily_budget_usd;
      if (a.triage !== undefined) body.triage = a.triage;
      if (a.reviews !== undefined) body.reviews = a.reviews;
      const r = await (deps.setBackground ?? jobsApi.save)(body);
      return { changed: "settings", result: `Background AI: $${r.daily_budget_usd} a day, look into every failure: ${r.triage ? "on" : "off"}, review runs by itself: ${r.reviews ? "on" : "off"}` };
    }
    case "background_job": {
      const r = await (deps.cancelJob ?? jobsApi.cancel)(a.id);
      return { result: `Job ${r.job.id}: ${r.job.status}` };
    }
    case "person": {
      if (a.op === "add" || a.op === "token") {
        const r = a.op === "add" ? await deps.addPerson(a.name, a.admin === true) : await deps.reissuePerson(a.name);
        return { result: `Token for ${r.person.name} shown once (Settings > People)`, issuedToken: { name: r.person.name, token: r.token } };
      }
      if (a.op === "admin") {
        await deps.setPersonAdmin(a.name, a.admin === true);
        return { result: `${a.name} is ${a.admin ? "an admin" : "not an admin"}` };
      }
      await deps.revokePerson(a.name);
      return { result: `${a.name} revoked; their token no longer works` };
    }
  }
}

/** The run's page, with its report open (the Run view picks the request up). */
function openReportPage(run: string, format: ReportFormat): void {
  window.location.hash = `#/runs/${encodeURIComponent(run)}`;
  requestReport(run, format);
}

/** "done: 5 nodes (plan done, deploy skipped)" */
/** What a tried step answered, for the card. */
export function trialSummary(t: StepTrial): string {
  if (t.error) return `It didn't work: ${t.error}`;
  const answer = typeof t.output === "string" ? t.output : JSON.stringify(t.output, null, 2);
  return [answer, ...t.schema_errors.map((e) => `Not as asked: ${e}`)].join("\n");
}

export function dryRunSummary(r: { status: string; error: string | null; nodes: { node: string; status: string }[] }): string {
  const odd = r.nodes.filter((n) => n.status !== "done").map((n) => `${n.node} ${n.status}`);
  return `${r.status}: ${r.nodes.length} node${r.nodes.length === 1 ? "" : "s"}${odd.length ? ` (${odd.join(", ")})` : ""}${r.error ? `; ${r.error}` : ""}`;
}

/** One line per table entry, e.g. `provider = openrouter`. */
export function settingLines(body: Record<string, unknown>): string[] {
  return Object.entries(body)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k} = ${typeof v === "string" ? v : JSON.stringify(v)}`);
}

/** The pipeline's editor name: `dev-cycle/pipeline.yaml` -> `dev-cycle/pipeline`. */
export function pipelineName(path: string): string {
  return path.replace(/\.yaml$/, "");
}

/** What goes to the server: text only, with what the user did about each proposal, so the
 * Chat knows what's already applied. */
export function toHistory(
  messages: ChatMessage[],
): { role: string; content: string; attachments?: string[] }[] {
  return messages.map((m) => {
    if (m.role === "user" || !m.reply)
      // keep attached images and files: what isn't sent here the Chat never hears of
      return { role: m.role, content: withFiles(m.content, m.files), ...(m.attachments?.length ? { attachments: m.attachments } : {}) };
    const done = m.reply.actions.map((a, i) => {
      const st = m.states?.[i]?.state ?? "pending";
      const label = actionTitle(a);
      return st === "applied"
        ? `${label}: applied`
        : st === "failed"
          ? `${label}: failed (${m.states?.[i]?.error ?? "?"})`
          : `${label}: not applied yet`;
    });
    return {
      role: "assistant",
      content: done.length
        ? `${m.reply.message}\n[proposals: ${done.join("; ")}]`
        : m.reply.message,
    };
  });
}

/** Actions "Apply all" can do without asking (not the ones that need their own click;
 * invalid ones wait). */
export function autoApplicable(m: ChatMessage): number[] {
  return (m.reply?.actions ?? [])
    .map((a, i) => [a, i] as const)
    .filter(([a, i]) => !needsOwnClick(a) && !a.issues.length && m.states?.[i]?.state !== "applied")
    .map(([, i]) => i);
}

/* ------------------------------------------------------- editor <-> assistant */

export interface OpenPipeline {
  name: string;
  source: string;
  dirty: boolean;
}

type Listener = () => void;

/** The pipeline open in the editor (published by Editor), and "this pipeline changed on disk"
 * notices (sent by the assistant after it writes one). */
class EditorLink {
  private open: OpenPipeline | null = null;
  private changed = new Set<(name: string) => void>();
  private listeners = new Set<Listener>();

  current(): OpenPipeline | null {
    return this.open;
  }

  publish(p: OpenPipeline | null): void {
    this.open = p;
    for (const fn of [...this.listeners]) fn();
  }

  subscribe = (fn: Listener): (() => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };

  onChanged(fn: (name: string) => void): () => void {
    this.changed.add(fn);
    return () => this.changed.delete(fn);
  }

  notifyChanged(name: string): void {
    for (const fn of [...this.changed]) fn(name);
  }
}

export const editorLink = new EditorLink();

/** Messages other parts of the UI hand to the assistant: text to send ("Fix this"), or a
 * ready reply to show as a card without asking the model (a triage, "Open in Chat"). */
class AssistantInbox {
  private queue: (string | ChatReply)[] = [];
  private listeners = new Set<() => void>();

  push(item: string | ChatReply): void {
    this.queue.push(item);
    for (const fn of [...this.listeners]) fn();
  }

  take(): string | ChatReply | undefined {
    return this.queue.shift();
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
}

export const assistantInbox = new AssistantInbox();

/* ------------------------------------------------------------------ storage */

const STORE_KEY = "agentline.assistant.chat";
const HARNESS_KEY = "agentline.assistant.harness";
const MODEL_KEY = "agentline.assistant.model";

/** The chat kept in the browser before phase 48 (moved into a server conversation once). */
export function loadChat(storage: () => Storage | null): ChatMessage[] {
  try {
    const v = storage()?.getItem(STORE_KEY);
    const parsed = v ? (JSON.parse(v) as unknown) : [];
    return Array.isArray(parsed) ? (parsed as ChatMessage[]) : [];
  } catch {
    return [];
  }
}

/** Drop the chat kept in the browser before phase 48 (it moved to the server). */
export function clearOldChat(storage: () => Storage | null): void {
  try {
    storage()?.removeItem(STORE_KEY);
  } catch {
    /* ignore */
  }
}

/** The messages as they are kept (PUT /assistant/conversations/{id}): applying/in-flight
 * states don't survive a reload. */
export function forStorage(messages: ChatMessage[]): ChatMessage[] {
  return messages.map((m) =>
    m.states
      ? {
          ...m,
          states: Object.fromEntries(
            Object.entries(m.states).map(([k, v]) => [
              k,
              v.state === "applying" ? { state: "pending" as const } : v,
            ]),
          ),
        }
      : m,
  );
}

/** "" = the engine's default (the first-run setup choice, else claude-code). */
export function loadHarness(storage: () => Storage | null): string {
  try {
    const s = storage();
    const old = s?.getItem("agentline.assistant.agent"); // its key before phase 35
    return s?.getItem(HARNESS_KEY) ?? (old === "llm" ? "builtin" : old) ?? "";
  } catch {
    return "";
  }
}

/** The model picked in the Chat panel; "" = the harness's default. */
export function loadChatModel(storage: () => Storage | null): string {
  try {
    return storage()?.getItem(MODEL_KEY) ?? "";
  } catch {
    return "";
  }
}

export function saveChatModel(storage: () => Storage | null, model: string): void {
  try {
    storage()?.setItem(MODEL_KEY, model);
  } catch {
    /* ignore */
  }
}

export function saveHarness(storage: () => Storage | null, harness: string): void {
  try {
    storage()?.setItem(HARNESS_KEY, harness);
  } catch {
    /* ignore */
  }
}

/* ------------------------------------------------------- Chat instructions */

/** Skills the instructions name in backticks (`interview-me`), like the engine's
 * chat_instructions.skill_names: shown under the editor so a typo is easy to spot. */
export function instructionSkills(text: string): string[] {
  return [...new Set([...text.matchAll(/`([a-z0-9][a-z0-9_.-]*)`/g)].map((m) => m[1]))];
}

/** The editor's buttons: Save when changed, Reset when not already the defaults. */
export function instructionsState(draft: string, saved: string, defaults: string): { dirty: boolean; canReset: boolean } {
  return { dirty: draft !== saved, canReset: saved !== defaults || draft !== saved };
}

/** The line under an image transcript card: who read it, and whether it was reused. */
export function transcriptByline(t: { by: string; edited: boolean; cached?: boolean }): string {
  if (t.edited) return "corrected by you";
  return `read by ${t.by}${t.cached ? " (saved from an earlier turn)" : ""}`;
}
