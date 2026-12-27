// Shapes of the /api responses (see src/agentline/api/*.py and pipeline/roundtrip.py).

export type NodeType = "agent" | "action" | "router" | "gate" | "wait" | "chat";
export const NODE_TYPES: NodeType[] = ["agent", "action", "router", "gate", "wait", "chat"];

/** `start:` — the node that takes a run's input, and how (src/agentline/pipeline/start.py). */
export interface StartPoint {
  node?: string;
  input?: "json" | "text";
  template?: Record<string, unknown>;
  /** the Start a run form: name -> label, help, kind, choices, required, default, example */
  fields?: Record<string, Partial<Omit<FormQuestion, "name">>>;
}

/** One question of a pipeline's Start a run form (`start.fields`). */
export interface FormQuestion {
  name: string;
  kind: "text" | "long" | "choice" | "number" | "yes-no" | "list";
  required: boolean;
  label?: string;
  help?: string;
  choices?: string[];
  default?: unknown;
  example?: unknown;
}

export type StartInput = "json" | "text" | "chat";

/** GET /runs/start-info: what the Start run popup needs. */
export interface StartInfo {
  node: string | null;
  input: StartInput;
  template: Record<string, unknown> | null;
  fields: string[];
  /** the form the pipeline describes, in order; absent when it describes none */
  form?: FormQuestion[];
  /** what this computer still needs before a run can start (agentline.preflight) */
  setup?: PreflightStatus;
  usual?: Usual | null;
}

/** What a pipeline's last finished runs took (src/agentline/usual.py); null: too few to say. */
export interface Usual {
  runs: number;
  /** working time, without waiting for people */
  seconds: number;
  usd: number;
  steps: Record<string, number>;
}

/** One thing to set up on this computer before a pipeline can run (src/agentline/preflight.py). */
export interface PreflightIssue {
  /** the step; null: the pipeline's defaults */
  node: string | null;
  kind: "harness" | "program" | "model" | "key" | "mcp" | "integration" | string;
  message: string;
  fix: string;
  /** the machine-readable fix behind the Fix button (preflight.py's module docstring) */
  action?: SetupAction | null;
}

/** One value a Fix form asks for (preflight.field): a plain label first, the name second. */
export interface SetupField {
  name: string;
  label: string;
  secret: boolean;
  placeholder?: string;
  help?: string;
  link?: string;
}

export type SetupAction =
  | { kind: "secret"; title: string; fields: SetupField[]; test?: "jira" | "github" }
  | { kind: "ai_tool"; harness: string; label: string }
  | { kind: "sign_in"; provider: string; label: string; command: string }
  | { kind: "install"; harness: string; label: string }
  | { kind: "settings"; tab: string; label: string }
  | { kind: "editor"; node: string | null; label: string; field?: string }
  | { kind: "connect"; label: string }
  | { kind: "check"; label: string };

export interface PreflightStatus {
  status: "ready" | "needs_setup";
  issues: PreflightIssue[];
}

/** A proposed run action on a gatekeeper message; it runs only after a Confirm. */
export interface RunCard {
  type: "approve" | "reject" | "retry" | "cancel";
  node?: string;
  comment?: string;
  state: "proposed" | "done" | "dismissed" | "failed";
  deploy?: boolean; // approving lets a deploy-class action run: confirm twice
  error?: string;
}

/** One message of a run's conversation with its chat start node (id 0: the first message). */
export interface RunMessage {
  id: number;
  run_id: string;
  at: number;
  role: "user" | "agent" | "system";
  text: string;
  via: string | null;
  detail: { actions?: RunCard[]; kind?: string; error?: boolean; [k: string]: unknown };
}

export interface ModelNode {
  id: string;
  type: string | null;
  fields: Record<string, unknown>;
  prev_id?: string; // set by the UI on rename so the server keeps the node's position
}

export interface ModelEdge {
  src: string;
  dst: string;
  when?: string | null;
  max_loops?: number | null;
  on_exhausted?: string | null;
  chain_index?: number;
}

export interface Issue {
  path: string;
  message: string;
  line: number | null;
  col: number | null;
  hint: string | null;
  node_id: string | null;
  field: string | null;
  edge_index: number | null;
  edge_indexes: number[];
}

export interface Model {
  name: string | null;
  /** the name people see; absent: made from `name` */
  title?: string | null;
  version: number | null;
  description: string | null;
  trigger: Record<string, unknown> | null;
  /** top-level `start:`; null when the file has none (the defaults apply) */
  start?: StartPoint | null;
  budget_usd: number | null;
  /** top-level `defaults:` (harness, model, max_turns); null when the file has none */
  defaults?: Defaults | null;
  nodes: ModelNode[];
  edges: ModelEdge[];
  issues: Issue[];
  /** this computer's preflight; null when not checked or the file doesn't parse */
  setup?: PreflightStatus | null;
}

export interface PipelineSummary {
  name: string;
  path: string;
  pipeline: string | null;
  /** the names people see, when they were given one */
  title?: string | null;
  step_titles?: Record<string, string>;
  description?: string;
  nodes: number;
  issues: number;
  setup?: PreflightStatus | null;
}

export interface FieldSpec {
  name: string;
  kind: string;
  required: boolean;
  options?: string[];
  source?: "runners" | "actions" | "waiters" | "workspaces" | "harnesses" | "models";
  suggest?: string[];
  keys?: string[];
  help?: string;
  min?: number;
}

/** One option of an action, as a form field (src/agentline/actions/catalog.py). */
export interface ActionParam {
  name: string;
  label: string;
  kind: "text" | "long" | "choice";
  required: boolean;
  help?: string;
  placeholder?: string;
  /** starts with the output of the step before */
  takes?: "result";
  /** no values from earlier steps */
  plain?: boolean;
  options?: [string, string][];
}

export interface ActionInfo {
  title: string;
  group: string;
  help?: string;
  gives?: string[];
  /** null: shown as names and values */
  params: ActionParam[] | null;
}

export interface NodeTypes {
  types: Record<string, { required: string[]; fields: FieldSpec[] }>;
  runners: string[];
  actions: string[];
  /** what each action is called and asks for (absent from older engines) */
  action_info?: Record<string, ActionInfo>;
  deploy_class_actions: string[];
  waiters: string[];
  workspaces: string[];
  edge: { on_exhausted: string[]; default_when: string };
  ai: AiSummary;
  harnesses: string[];
  models: string[];
  defaults: { fields: string[] };
  /** names in the fetched skill library (empty until it's fetched) */
  skills?: string[];
}

// -- AI harnesses and model sources (src/agentline/agents.py `summary`, api/settings.py) -------

export interface Defaults {
  harness?: string;
  model?: string;
  max_turns?: number;
}

export interface HarnessKindInfo {
  runner: string;
  provider_types: string[];
  needs_model: boolean;
  subscription: boolean;
  default_bin: string | null;
  description: string;
}

export interface ProviderInfo {
  name: string;
  type: string; // anthropic | openai-compatible
  base_url: string | null;
  api_key_env: string | null;
  auth: string; // api-key | subscription
  headers: Record<string, string>;
  description: string;
  implicit: boolean;
  builtin?: boolean; // a built-in source (removing it lists it under [removed] providers)
  ready?: boolean; // its key is set / Claude Code is logged in
  not_ready?: string | null; // why not
  connected?: boolean; // usable now: shown as a group on the Models page
  user_set?: boolean; // set up by you: shown under "Needs attention" when not connected
}

export interface ModelInfo {
  name: string;
  provider: string;
  model: string;
  input_usd_per_mtok: number | null;
  output_usd_per_mtok: number | null;
  max_tokens: number | null;
  temperature: number | null;
  description: string;
  implicit?: boolean; // built in (not in agentline.toml)
  ready?: boolean; // its source can be used now
  hidden?: boolean; // kept out of every picker (the eye on the Models page)
}

export interface HarnessInfo {
  name: string;
  kind: string;
  bin: string | null;
  model: string | null;
  extra_args: string[];
  env: string[] | null;
  description: string;
  implicit: boolean;
  /** null: needs no program (builtin); else is its program on PATH */
  installed?: boolean | null;
}

export interface HarnessPreset extends HarnessInfo {
  installed: boolean; // its program is on PATH
}

export interface AiSummary {
  kinds: Record<string, HarnessKindInfo>;
  providers: ProviderInfo[];
  models: ModelInfo[];
  harnesses: HarnessInfo[];
  /** CLI harnesses that aren't set up yet ("+ Add a harness…") */
  presets?: HarnessPreset[];
  compatible_models: Record<string, string[]>; // usable models only (source ready)
  /** What a step naming no harness and no model runs on: the AI tool picked in setup, else builtin. */
  default_harness?: string;
  default_model?: string | null;
  removed_builtins?: string[];
}

export interface KeyStatus {
  name: string;
  set: boolean;
  source: string | null; // "environment" | "secrets file" | null
  /** the feature whose page sets it: provider:<name>, mcp:<name>, chat:<platform>, github;
   * null: General > Other keys */
  owner?: string | null;
}

export interface McpServer {
  name: string;
  transport: string;
  command?: string;
  args?: string[];
  env?: Record<string, string>;
  url?: string;
  headers?: Record<string, string>;
  description?: string;
  keys?: string[];
  enabled?: boolean;
  /** run reviews may replay nodes with it (probes); off: probes run without it */
  probe_safe?: boolean;
  /** pipeline nodes that allow it (`mcp: [name]`) */
  used_by?: { pipeline: string; node: string }[];
}

/** An MCP server found in another tool's config (GET /api/mcp/detect). Never a secret value:
 * `secrets` are the keys that move to the secrets file on import. */
export interface DetectedMcp {
  id: string;
  source: string;
  path: string;
  name: string;
  suggested: string;
  status: "new" | "configured" | "problem";
  problem?: string | null;
  transport?: string;
  command?: string;
  args?: string[];
  url?: string;
  env?: Record<string, string>;
  headers?: Record<string, string>;
  secrets: { key: string; from: string }[];
}

export interface Settings extends AiSummary {
  keys: KeyStatus[];
  mcp?: McpServer[];
  config_path: string;
  note?: string;
}

export type SettingsSection = "providers" | "models" | "harnesses" | "mcp";

export interface TestedModel {
  id: string;
  name: string;
  free: boolean;
  /** a built-in pick for this source (reliable, low-cost); listed first */
  recommended?: boolean;
  context_length: number | null;
}

export interface ProviderTest {
  ok: boolean;
  count?: number;
  models: TestedModel[];
  error?: string;
}

/** A subscription source's Claude Code login (`claude auth status`). */
export interface ClaudeLogin {
  cli: string | null;
  logged_in: boolean;
  method?: string | null;
  subscription?: string | null;
  email?: string | null;
  error?: string;
}

export interface DetectResult {
  found: boolean;
  bin?: string;
  version?: string | null;
  error?: string;
  note?: string;
}

export interface Run {
  id: string;
  flow: string;
  /** which steps and connections it started with (not the instructions in them) */
  flow_hash?: string;
  status: string;
  payload: unknown;
  cost_usd: number;
  budget_usd: number | null;
  error: string | null;
  created_at: number;
  updated_at: number;
  terminal: boolean;
  /** `list:<list>:<row>` for a run a list started */
  dedupe_key?: string | null;
  /** on GET /runs/{id} (see RunRow) */
  list?: ListRef | null;
  title?: string;
  number?: number;
  named?: boolean;
  pinned?: boolean;
  archived?: boolean;
  /** Only waiting for a provider's usage limit to reset; `error` says until when. */
  limit_wait?: boolean;
}

/** One of the runs made from each other by asking for changes. */
export interface RunVersion extends RunRow {
  version: number;
  /** the version it changed */
  of: number | null;
  /** what was asked for */
  asked: string;
}

/** One line of the run list (GET /runs/search, /runs/latest): a run without its input. */
export interface RunRow {
  id: string;
  flow: string;
  /** its number within the pipeline, 1 for the oldest */
  number: number;
  /** the name a person gave it, else one from its result or input; "" when there is none */
  title: string;
  /** `title` is a person's */
  named: boolean;
  status: string;
  error: string | null;
  limit_wait?: boolean;
  terminal: boolean;
  cost_usd: number;
  created_at: number;
  updated_at: number;
  pinned: boolean;
  archived: boolean;
  /** the list that started it */
  list?: ListRef | null;
}

/** A run's place in a list (Run a list). */
export interface ListRef {
  id: string;
  title: string;
  row: number;
}

export interface RunPage {
  runs: RunRow[];
  /** the pinned group; only on the first page */
  pinned: RunRow[];
  next_cursor: string | null;
  /** pipelines that have runs; only on the first page */
  pipelines?: string[];
  /** older runs are still being read: a search may miss some */
  catching_up: boolean;
}

export interface Execution {
  id: string;
  node_id: string;
  iteration: number;
  key: string;
  status: string;
  limit_wait?: boolean;
  attempt: number;
  reclaims: number;
  cost_usd: number;
  reason: string | null;
  error: string | null;
  detail: Record<string, unknown>;
  result_ref: string | null;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
}

export interface LineageItem {
  name: string;
  hash: string;
  summary: string;
  size: number | null;
  from?: string | null;
  /** a person corrected it before approving; from: hash of the step's own version */
  edited?: { by: string; at: number; from: string };
}

export interface LineageEntry {
  execution_id: string;
  node: string;
  node_id: string;
  iteration: number;
  status: string;
  reads: LineageItem[];
  writes: LineageItem[];
}

export interface NextCommand {
  node: string | null;
  command: string;
  description: string;
}

/** Ask for changes is possible (agentline.tryagain.offer): `again` names the steps that act and run again. */
export interface Changes {
  /** steps that save or send, and run again */
  again: string[];
  /** earlier steps that keep their result (spec 035) */
  kept?: string[];
}

export interface RunDetail {
  run: Run;
  executions: Execution[];
  lineage: LineageEntry[];
  effects: Record<string, unknown>[];
  costs: Record<string, unknown>[];
  pipeline: { name: string; model: Model } | null;
  next_commands: NextCommand[];
  /** for_each items (api/runs.py task_dict) */
  tasks?: TaskInfo[];
  /** per node: tasks pending / running / done / failed (a plain node counts as one task) */
  node_counts?: Record<string, TaskCounts>;
  /** waiting gate -> the steps whose output can be corrected there, with its hash (agentline.gateedits) */
  editable?: Record<string, Record<string, string>>;
  /** why the last try of a step that is tried again failed, in plain words */
  retry_reason?: string | null;
  /** while the run goes: what this pipeline usually takes */
  usual?: Usual | null;
  /** a failure whose cause is plain (agentline.words.known_failure); `provider`: the AI provider
   * itself is the problem, so the Chat can't help */
  failure?: { summary: string; fix: string; link?: string; link_label?: string; provider?: string } | null;
  /** null: changes can't be asked for on this run */
  changes?: Changes | null;
}

export interface TaskCounts {
  total: number;
  pending: number;
  running: number;
  done: number;
  failed: number;
}

export interface TaskInfo {
  execution_id: string;
  idx: number;
  node_id: string;
  iteration: number;
  status: string;
  attempts: number;
  item: unknown;
  error: string | null;
  started_at: number | null;
  finished_at: number | null;
}

export interface JournalEntry {
  id: number;
  at: number;
  execution_id: string | null;
  node_id: string | null;
  iteration: number;
  task: number | null;
  kind: string;
  message: string;
  detail: Record<string, unknown>;
}

export interface ArtifactValue {
  hash: string;
  kind: string;
  media_type: string;
  size: number;
  summary?: string;
  encoding: "json" | "text" | "base64";
  value: unknown;
  truncated: boolean;
}

// -- first-run setup (api/setup.py) -----------------------------------------------------------

/** Step 1: a model source and whether it can be used now (setup.source_status). */
export interface SetupSource {
  id: string;
  title: string;
  description: string;
  type: string;
  /** the env var holding its key; null for a login or a keyless local server */
  key: string | null;
  available: boolean;
  hint: string;
  local_models: string[];
}

/** Step 2: a harness, whether it can run now, and the models it can use (setup.harness_status). */
export interface SetupHarness {
  id: string;
  kind: string;
  title: string;
  description: string;
  available: boolean;
  hint: string;
  models: string[];
  /** the model picked by default; null = the harness's own default */
  model: string | null;
  /** the program it needs (claude, codex, aider, opencode, hermes); null for the built-in harness */
  cli: string | null;
  /** false: installed but not set up yet; choosing it adds it to Settings > Harnesses */
  configured?: boolean;
}

export interface SetupStatus {
  ready: boolean;
  first_run: boolean;
  needs_setup: boolean;
  choice: { harness: string; model: string | null } | null;
  assistant: { harness: string; model: string | null } | null;
  sources: SetupSource[];
  harnesses: SetupHarness[];
  managed: string | null;
}
