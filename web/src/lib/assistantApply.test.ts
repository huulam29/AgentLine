import { describe, expect, it } from "vitest";
import {
  actionDetails,
  actionTitle,
  applyAction,
  autoApplicable,
  cardInput,
  dryRunSummary,
  instructionSkills,
  instructionsState,
  needsOwnClick,
  filesFor,
  type ApplyDeps,
  type AssistantAction,
  type ChatMessage,
} from "./assistant";
import { browserZone, type ScheduleDetail } from "./schedules";
import type { WatchDetail } from "./watches";
import type { Lesson, Probe, ReviewRecord } from "./review";
import type { TriageRecord } from "./triage";

/** A fake API that records each call as "name arg1 arg2 …". */
function fakeDeps(): { deps: ApplyDeps; calls: string[] } {
  const calls: string[] = [];
  const rec =
    <T,>(name: string, out: T) =>
    async (...args: unknown[]): Promise<T> => {
      calls.push([name, ...args.map((a) => (typeof a === "string" ? a : JSON.stringify(a)))].join(" "));
      return out;
    };
  const deps: ApplyDeps = {
    putSetting: rec("putSetting", {}),
    deleteSetting: rec("deleteSetting", {}),
    claudeLogout: rec("claudeLogout", {}),
    chooseModels: rec("chooseModels", { note: "Added 1, removed 0 models." }),
    modelVisibility: rec("modelVisibility", {}),
    putSecret: rec("putSecret", {}),
    deleteSecret: rec("deleteSecret", {}),
    setupChoice: rec("setupChoice", {}),
    putAboutYou: rec("putAboutYou", {}),
    teachStep: rec("teachStep", { added: true }),
    putChatInstructions: rec("putChatInstructions", {}),
    fetchSkills: rec("fetchSkills", {}),
    installSkills: rec("installSkills", { result: { installed: ["docker-build"] } }),
    putSkill: rec("putSkill", {}),
    deleteSkill: rec("deleteSkill", {}),
    importMcp: rec("importMcp", { imported: ["github"], keys_set: ["GH"] }),
    chatPair: rec("chatPair", { code: "123", link: "https://t.me/bot?start=123" }),
    chatTest: rec("chatTest", {}),
    chatUnlink: rec("chatUnlink", {}),
    chatNotify: rec("chatNotify", {}),
    native: rec("native", { path: "/p" }),
    macApp: () => true, // the engine rows below are the Mac app's; browser cases set false
    restartEngine: rec("restartEngine", {}),
    setPipelinesDir: rec("setPipelinesDir", { pipelines_dir: "/srv/p", note: null, seeded: false }),
    reveal: rec("reveal", {}),
    exportReports: rec("exportReports", {}),
    backup: rec("backup", { filename: "agentline-backup-1.zip" }),
    setDailyBackup: rec("setDailyBackup", { folder: "/b" }),
    restoreBackup: rec("restoreBackup", { result: "Restoring: the engine is restarting" }),
    startInfo: rec("startInfo", { setup: { status: "ready", issues: [] } }),
    incidentSeen: rec("incidentSeen", {}),
    assistantApply: rec("assistantApply", { name: "dev/pipeline" }),
    exportPipeline: rec("exportPipeline", { filename: "dev.agentline.zip" }),
    importPipeline: rec("importPipeline", { name: "imported/pipeline", issues: [], applied: ["models.x"] }),
    tryStep: rec("tryStep", { output: "Fine", error: null, schema_errors: [], cost_usd: 0, seconds: 1, notes: [] }),
    dryRun: rec("dryRun", { status: "done", error: null, nodes: [{ node: "a", status: "done" }, { node: "b", status: "skipped" }] }),
    historyRestore: rec("historyRestore", {}),
    watches: {
      set: rec("watchSet", { watch: { folder: "~/Offers" } } as unknown as WatchDetail),
      pause: rec("watchPause", {} as WatchDetail),
      resume: rec("watchResume", {} as WatchDetail),
      clear: rec("watchClear", {} as WatchDetail),
    },
    schedules: {
      get: rec("scheduleGet", { schedule: null } as unknown as ScheduleDetail),
      set: rec("scheduleSet", { schedule: { sentence: "Every day at 8:00 AM, UTC" } } as unknown as ScheduleDetail),
      pause: rec("schedulePause", {} as ScheduleDetail),
      resume: rec("scheduleResume", {} as ScheduleDetail),
      clear: rec("scheduleClear", {} as ScheduleDetail),
    },
    duplicatePipeline: rec("duplicatePipeline", { name: "demo-copy/pipeline", title: "Demo (copy)", automatic: true }),
    renamePipeline: rec("renamePipeline", undefined),
    restorePipeline: rec("restorePipeline", {}),
    purgePipeline: rec("purgePipeline", {}),
    deletePipeline: rec("deletePipeline", { deleted: "demo/pipeline", removed: "demo/" }),
    createFromTemplate: rec("createFromTemplate", { name: "meeting-notes/pipeline" }),
    tryWithExample: rec("tryWithExample", undefined) as unknown as (p: string) => void,
    setVision: rec("setVision", {}),
    startRun: rec("startRun", { run_id: "r42" }),
    startList: rec("startList", { id: "l1" }),
    listDo: rec("listDo", {}),
    handOnList: rec("handOnList", {}),
    openListAgain: rec("openListAgain", {}),
    openNewList: rec("openNewList", undefined) as unknown as (p: string) => void,
    openWithFiles: rec("openWithFiles", undefined) as unknown as ApplyDeps["openWithFiles"],
    chatFiles: () => [{ name: "a.pdf", text: "Dear", words: 1 }],
    sendRunMessage: rec("sendRunMessage", { id: 1 }),
    retryRun: rec("retryRun", { retried: 2 }),
    askChanges: rec("askChanges", { run_id: "r44" }),
    tryAgain: rec("tryAgain", { run_id: "r43", feedback: "shorter" }),
    openRuns: rec("openRuns", undefined),
    openCompare: rec("openCompare", undefined),
    editRun: rec("editRun", {}),
    archiveRuns: rec("archiveRuns", { changed: ["r1"], skipped: [{ id: "r2", reason: "This run is still going." }] }),
    deleteRuns: rec("deleteRuns", { deleted: ["r1"], skipped: [{ id: "r2", reason: "This run hasn't ended." }] }),
    approve: rec("approve", {}),
    reject: rec("reject", {}),
    updateIssue: rec("updateIssue", {}),
    deleteIncident: rec("deleteIncident", {}),
    clearIncidents: rec("clearIncidents", {}),
    setBudget: rec("setBudget", {}),
    addLesson: rec("addLesson", {}),
    triageRun: rec("triageRun", { id: "t1", status: "done", verdict: "ai-instruction", summary: "No steps.", error: null } as unknown as TriageRecord),
    triageGithub: rec("triageGithub", { github: { url: "https://github.test/o/r/issues/1" } } as unknown as TriageRecord),
    githubSave: rec("githubSave", {}),
    githubLogin: rec("githubLogin", { state: "waiting", code: "AB12-CD34", url: "https://github.com/login/device", error: null }),
    githubTest: rec("githubTest", { ok: true, repo: "o/r", error: null }),
    reviewRun: rec("reviewRun", { id: "v1", status: "done", summary: "Two loops at write.", error: null } as unknown as ReviewRecord),
    reviewProbe: rec("reviewProbe", { status: "done", verdict: "better", error: null } as unknown as Probe),
    lessonAdd: rec("lessonAdd", { id: 3 } as unknown as Lesson),
    archiveConversation: rec("archiveConversation", {}),
    rate: rec("rate", {}),
    setTelemetry: rec("setTelemetry", { enabled: true, endpoint: "http://c:4318" } as never),
    testTelemetry: rec("testTelemetry", { ok: true }),
    openReport: (...args: unknown[]) => void calls.push(["openReport", ...args].join(" ")),
    addPerson: rec("addPerson", { person: { name: "bob", admin: false, created_at: 1 }, token: "alp_secret" }),
    reissuePerson: rec("reissuePerson", { person: { name: "bob", admin: false, created_at: 1 }, token: "alp_new" }),
    setPersonAdmin: rec("setPersonAdmin", {}),
    revokePerson: rec("revokePerson", {}),
  };
  return { deps, calls };
}

const act = (a: Record<string, unknown>): AssistantAction => ({ issues: [], ...a }) as unknown as AssistantAction;

// every action type: what applying calls, and what it reports
const CASES: [Record<string, unknown>, string, Record<string, unknown>?][] = [
  [{ type: "setting", section: "mcp", name: "gh", body: { command: "npx", enabled: false } }, 'putSetting mcp gh {"command":"npx","enabled":false}', { changed: "settings" }],
  [{ type: "delete_setting", section: "models", name: "m" }, "deleteSetting models m false", { changed: "settings" }],
  [
    { type: "delete_setting", section: "providers", name: "or", with_models: true },
    "deleteSetting providers or true",
    { changed: "settings" },
  ],
  [{ type: "source_models", provider: "or", models: ["a/b"] }, 'chooseModels or ["a/b"]', { result: "Added 1, removed 0 models." }],
  [{ type: "model_visibility", model: "free", hidden: true }, "modelVisibility free true", {}],
  [{ type: "delete_key", name: "K" }, "deleteSecret K"],
  [{ type: "chat_uses", harness: "codex", model: "gpt" }, "setupChoice codex gpt"],
  [{ type: "chat_instructions", text: "- Be brief." }, "putChatInstructions - Be brief.", { result: "Used from the next message on" }],
  [{ type: "teach_step", pipeline: "p", node: "w", rule: "Be brief." }, "teachStep p w Be brief.", { changed: "pipelines", result: "Added to the step's instructions" }],
  [{ type: "auto_backup", on: true, folder: "/b" }, "setDailyBackup true /b", { result: "Backs up every day into /b" }],
  [{ type: "about_you", text: "I bake." }, "putAboutYou I bake.", { result: "AI steps use it from now on" }],
  [{ type: "fetch_skills" }, "fetchSkills"],
  [{ type: "skill", name: "ours", body: "b" }, "putSkill ours  b"],
  [{ type: "delete_skill", name: "ours" }, "deleteSkill ours"],
  [{ type: "install_skills", source: "docker/skills", names: ["docker-build"] }, `installSkills docker/skills ["docker-build"]`],
  [{ type: "mcp_import", items: [{ id: "claude-code:github" }] }, 'importMcp [{"id":"claude-code:github"}]', { result: "Imported github; keys saved: GH" }],
  [{ type: "chat_app", platform: "telegram", op: "pair" }, "chatPair telegram", { result: "Open https://t.me/bot?start=123 and press Start" }],
  [{ type: "chat_app", platform: "slack", op: "test" }, "chatTest slack"],
  [{ type: "chat_app", platform: "slack", op: "unlink" }, "chatUnlink slack"],
  [{ type: "chat_notify", gates: false, done: true }, 'chatNotify {"gates":false,"done":true}'],
  [{ type: "engine", op: "restart" }, "native engine.restart"],
  [{ type: "engine", op: "choose_folder" }, "native folder.choose"],
  [{ type: "pipeline", path: "dev/pipeline.yaml", yaml: "y" }, "assistantApply dev/pipeline.yaml y {}", { changed: "pipelines", pipeline: "dev/pipeline" }],
  [{ type: "export", pipeline: "dev" }, "exportPipeline dev", { result: "Saved dev.agentline.zip" }],
  [{ type: "try_step", pipeline: "dev", node: "plan" }, 'tryStep dev plan {}', { result: "Fine" }],
  [{ type: "dry_run", pipeline: "dev", payload: { k: 1 } }, 'dryRun {"name":"dev","payload":{"k":1}}', { result: "done: 2 nodes (b skipped)" }],
  [{ type: "restore", pipeline: "dev", commit: "abcdef12" }, "historyRestore dev abcdef12", { changed: "pipelines", pipeline: "dev" }],
  [
    { type: "watch_folder", op: "set", pipeline: "offers", folder: "~/Offers", into: "text" },
    'watchSet offers {"folder":"~/Offers","into":"text"}',
    { changed: "pipelines" },
  ],
  [{ type: "watch_folder", op: "pause", pipeline: "offers" }, "watchPause offers", { changed: "pipelines" }],
  [{ type: "start_run", pipeline: "dev-cycle", payload: { key: "T-1" } }, 'startRun dev-cycle {"key":"T-1"}', { run: "r42" }],
  [{ type: "start_run", pipeline: "helpdesk", text: "fix login" }, "startRun helpdesk {} fix login", { run: "r42" }],
  [
    { type: "run_list", pipeline: "dev", title: "June", rows: [{ text: "a" }, { text: "b", n: 2 }], shared: { tone: "Formal" } },
    'startList {"pipeline":"dev","rows":[["text","n"],["a",""],["b","2"]],"header":true,"mapping":{"text":0,"n":1},"shared":{"tone":"Formal"}} June',
    { result: "Started", list: "l1" },
  ],
  [{ type: "run_list", pipeline: "dev", files: true }, 'openNewList dev [{"name":"a.pdf","text":"Dear","words":1}]', {}],
  [{ type: "start_run", pipeline: "dev", files: true, payload: { tone: "Formal" } }, 'openWithFiles dev [{"name":"a.pdf","text":"Dear","words":1}] {"tone":"Formal"}', {}],
  [{ type: "run_list", pipeline: "dev" }, "openNewList dev", { result: "Opened Run a list" }],
  [{ type: "list", list: "l1", op: "retry" }, "listDo l1 retry", { list: "l1" }],
  [{ type: "list", list: "l1", op: "again" }, "openListAgain l1", { list: "l1" }],
  [{ type: "list", list: "l1", op: "use" }, "handOnList l1", { list: "l1" }],
  [{ type: "run_message", run: "r1", text: "retry qa" }, "sendRunMessage r1 retry qa", { run: "r1", result: "Sent" }],
  [{ type: "retry", run: "r1", node: "plan" }, "retryRun r1 plan", { result: "Retried 2 steps" }],
  [{ type: "ask_changes", run: "r1", feedback: "shorter" }, "askChanges r1 shorter", { run: "r44", result: "A new run is making the changes" }],
  [{ type: "try_again", run: "r1", feedback: "shorter" }, "tryAgain r1 shorter", { run: "r43", result: "Started a new run with the feedback: shorter" }],
  [{ type: "run_edit", runs: ["r1"], title: "Travel", pinned: true }, 'editRun r1 {"title":"Travel","pinned":true}', { run: "r1", result: "Done" }],
  [{ type: "run_delete", runs: ["r1", "r2"] }, 'deleteRuns ["r1","r2"]', { result: "Deleted the run for good. 1 couldn't be: This run hasn't ended." }],
  [{ type: "run_edit", runs: ["r1", "r2"], archived: true }, 'archiveRuns ["r1","r2"] true', { result: "Done, except 1: This run is still going." }],
  [{ type: "compare_runs", runs: ["r1", "r2"] }, "openCompare r1 r2", { result: "Opened the comparison" }],
  [{ type: "find_runs", search: "travel", show: "done" }, 'openRuns {"q":"travel","show":"done","pipeline":""}', { result: "Opened the Runs list" }],
  [{ type: "gate", run: "r1", node: "ok", decision: "approve", comment: "ship" }, "approve r1 ok ship", { run: "r1" }],
  [{ type: "gate", run: "r1", node: "ok", decision: "approve", edits: { write: "Hi" } }, `approve r1 ok  ${JSON.stringify({ write: { value: "Hi" } })}`, { run: "r1" }],
  [{ type: "gate", run: "r1", node: "ok", decision: "reject" }, "reject r1 ok "],
  [{ type: "issue", number: 3, status: "fixed", note: "done" }, 'updateIssue 3 {"status":"fixed","note":"done"}'],
  [{ type: "issue", number: 3, status: "fixed", same: true }, 'updateIssue 3 {"status":"fixed","same":true}'],
  [{ type: "incident", op: "delete", id: "i1" }, "deleteIncident i1"],
  [{ type: "incident", op: "clear" }, "clearIncidents"],
  [{ type: "budget", monthly_usd: 25 }, "setBudget 25"],
  [{ type: "budget", monthly_usd: null }, "setBudget null"],
  [{ type: "triage", run: "r1", node: "build" }, "triageRun r1 build", { run: "r1", result: "The instructions: No steps.", triage: { id: "t1" } }],
  [{ type: "lesson", text: "Give planners a schema." }, "addLesson Give planners a schema.", { changed: "settings", result: "Added to the Chat instructions" }],
  [{ type: "report_issue", triage: "t1" }, "triageGithub t1", { result: "Reported: https://github.test/o/r/issues/1" }],
  [{ type: "github", op: "save", repo: "o/r", auto: true }, 'githubSave {"repo":"o/r","auto":true}', { changed: "settings", result: "Reports go to o/r" }],
  [{ type: "github", op: "login" }, "githubLogin", { result: "Enter code AB12-CD34 at https://github.com/login/device (Settings > General shows when it's done)" }],
  [{ type: "github", op: "test" }, "githubTest", { result: "Can open issues in o/r" }],
  [{ type: "duplicate_pipeline", pipeline: "demo/pipeline", title: "Two" }, "duplicatePipeline demo/pipeline Two", { changed: "pipelines", pipeline: "demo-copy/pipeline", result: "Created Demo (copy). It doesn't start by itself." }],
  [{ type: "rename_pipeline", pipeline: "demo/pipeline", title: "週報" }, "renamePipeline demo/pipeline 週報", { changed: "pipelines", pipeline: "demo/pipeline", result: "Renamed to 週報" }],
  [{ type: "deleted_pipeline", op: "restore", id: "d1" }, "restorePipeline d1", { changed: "pipelines", result: "Restored" }],
  [{ type: "deleted_pipeline", op: "purge", id: "d1" }, "purgePipeline d1", { changed: "pipelines", result: "Deleted for good" }],
  [{ type: "delete_pipeline", pipeline: "demo/pipeline" }, "deletePipeline demo/pipeline", { changed: "pipelines", result: "Deleted demo/" }],
  [{ type: "use_template", template: "meeting-notes" }, "createFromTemplate meeting-notes meeting-notes", { changed: "pipelines", pipeline: "meeting-notes/pipeline", result: "Created meeting-notes" }],
  [{ type: "chat_vision", choice: "haiku-api" }, "setVision haiku-api", { changed: "settings" }],
  [{ type: "review", run: "r1" }, "reviewRun r1", { run: "r1", result: "Two loops at write.", review: { id: "v1" } }],
  [{ type: "probe", review: "v1", index: 0 }, "reviewProbe v1 0", { result: "Probe: better than the original (1 run)" }],
  [{ type: "conversation", op: "archive", id: "c-1" }, "archiveConversation c-1 true", { conversations: true, result: "Archived (History > Archived)" }],
  [{ type: "conversation", op: "unarchive", id: "c-1" }, "archiveConversation c-1 false", { conversations: true, result: "Back in History" }],
  [{ type: "feedback", run: "r1", rating: "down", comment: "no tests" }, "rate r1 down no tests null", { run: "r1", result: "Recorded; the run review will read it" }],
  [{ type: "feedback", run: "r1", rating: "up", node: "plan" }, "rate r1 up  plan", { result: "Recorded" }],
  [{ type: "run_report", run: "r1" }, "openReport r1 md", { run: "r1" }],
  [{ type: "run_report", run: "r1", format: "json" }, "openReport r1 json"],
  [{ type: "telemetry", enabled: true, endpoint: "http://c:4318" }, 'setTelemetry {"enabled":true,"endpoint":"http://c:4318"}', { changed: "settings", result: "Telemetry on: http://c:4318" }],
  [{ type: "telemetry", op: "test" }, "testTelemetry", { result: "The collector answered" }],
  [{ type: "person", op: "add", name: "bob", admin: true }, "addPerson bob true", { issuedToken: { name: "bob", token: "alp_secret" } }],
  [{ type: "person", op: "token", name: "bob" }, "reissuePerson bob", { issuedToken: { name: "bob", token: "alp_new" } }],
  [{ type: "person", op: "admin", name: "bob", admin: false }, "setPersonAdmin bob false", { result: "bob is not an admin" }],
  [{ type: "person", op: "revoke", name: "bob" }, "revokePerson bob", { result: "bob revoked; their token no longer works" }],
  [
    { type: "pipeline_lesson", pipeline: "dev/pipeline", node: "write", cue: "when x", lesson: "do y", confidence: "high", why: "w" },
    'lessonAdd dev/pipeline {"node":"write","cue":"when x","lesson":"do y","confidence":"high"}',
    { changed: "pipelines", result: "Lesson L3 is in the pipeline's lesson library" },
  ],
];

describe("Chat parity: applying each action", () => {
  for (const [a, call, out] of CASES) {
    it(`${String(a.type)} ${String(a.op ?? a.decision ?? "")}`, async () => {
      const { deps, calls } = fakeDeps();
      const r = await applyAction(act(a), deps);
      expect(calls).toEqual([call]);
      if (out) expect(r).toMatchObject(out);
      expect(actionTitle(act(a))).toBeTruthy();
    });
  }

  it("a person's new token is kept out of the card's result (shown once in a popup)", async () => {
    const { deps } = fakeDeps();
    const r = await applyAction(act({ type: "person", op: "add", name: "bob" }), deps);
    expect(r.result).not.toContain("alp_secret");
    expect(needsOwnClick(act({ type: "person", op: "revoke", name: "bob" }))).toBe(true);
  });

  it("a key's value goes to /api/secrets only, and is required", async () => {
    const { deps, calls } = fakeDeps();
    await expect(applyAction(act({ type: "key", name: "K" }), deps)).rejects.toThrow("value");
    await applyAction(act({ type: "key", name: "K" }), deps, { value: "sk-1" });
    expect(calls).toEqual(["putSecret K sk-1"]);
    expect(cardInput(act({ type: "key", name: "K" }))).toBe("secret");
  });

  it("import needs a file picked on the card", async () => {
    const { deps, calls } = fakeDeps();
    const a = act({ type: "import", folder: "x", apply_settings: true });
    expect(cardInput(a)).toBe("file");
    await expect(applyAction(a, deps)).rejects.toThrow(".zip");
    const r = await applyAction(a, deps, { file: new Blob(["zip"]) });
    expect(calls[0]).toMatch(/^importPipeline .* {"folder":"x","applySettings":true}$/);
    expect(r).toMatchObject({ changed: "pipelines", pipeline: "imported/pipeline", result: "Imported imported/pipeline; settings added: models.x" });
  });
});

describe("use_template", () => {
  it("opens the example, and finds a free name only when none was asked for", async () => {
    const { deps, calls } = fakeDeps();
    const real = deps.createFromTemplate;
    let n = 0;
    deps.createFromTemplate = async (t, name) => {
      if (++n === 1) throw Object.assign(new Error("taken"), { status: 409 });
      await real(t, name);
      return { name: `${name}/pipeline` };
    };
    const r = await applyAction(act({ type: "use_template", template: "meeting-notes", example: true }), deps);
    expect(calls).toEqual(["createFromTemplate meeting-notes meeting-notes-2", "tryWithExample meeting-notes-2"]);
    expect(r.pipeline).toBeUndefined();
    n = 0;
    await expect(applyAction(act({ type: "use_template", template: "t", name: "mine" }), deps)).rejects.toThrow("taken");
  });
});

describe("Chat cards", () => {
  it("Apply all skips deletes, gates, runs, the engine, downloads and anything needing input", () => {
    const m: ChatMessage = {
      role: "assistant",
      content: "",
      reply: {
        message: "",
        choices: [],
        harness: "claude-code",
        cost_usd: 0,
        actions: [
          act({ type: "budget", monthly_usd: 5 }),
          act({ type: "gate", run: "r", node: "g", decision: "approve" }),
          act({ type: "delete_setting", section: "harnesses", name: "a" }),
          act({ type: "chat_notify", gates: true }),
          act({ type: "start_run", pipeline: "p" }),
          act({ type: "engine", op: "restart" }),
          act({ type: "issue", number: 1, status: "fixed" }),
          act({ type: "export", pipeline: "p" }),
        ],
      },
    };
    expect(autoApplicable(m)).toEqual([0, 3, 6]);
    expect(needsOwnClick(act({ type: "gate", run: "r", node: "g", decision: "reject" }))).toBe(true);
    // triage costs a model call and a GitHub issue is public: each waits for its own click
    expect(needsOwnClick(act({ type: "triage", run: "r" }))).toBe(true);
    expect(needsOwnClick(act({ type: "report_issue", triage: "t1" }))).toBe(true);
    // reviews and probes cost model calls; a lesson is part of Apply all
    expect(needsOwnClick(act({ type: "review", run: "r" }))).toBe(true);
    expect(needsOwnClick(act({ type: "probe", review: "v1", index: 0 }))).toBe(true);
    expect(needsOwnClick(act({ type: "pipeline_lesson", pipeline: "p", node: "n", cue: "c", lesson: "l" }))).toBe(false);
    expect(needsOwnClick(act({ type: "lesson", text: "x" }))).toBe(false);
  });

  it("titles and details say what applying does", () => {
    expect(actionTitle(act({ type: "setting", section: "mcp", name: "gh", body: { enabled: false } }))).toBe("Turn off MCP server gh");
    expect(actionTitle(act({ type: "gate", run: "r1", node: "deploy", decision: "reject" }))).toBe("Reject deploy in run r1");
    expect(actionTitle(act({ type: "budget", monthly_usd: null }))).toBe("Remove the monthly budget");
    expect(actionTitle(act({ type: "triage", run: "r1", node: "build" }))).toBe("Find the cause: run r1 at build");
    expect(actionDetails(act({ type: "lesson", text: "Give planners a schema." }))).toEqual(["- Give planners a schema."]);
    expect(actionTitle(act({ type: "mcp_import", items: [{ id: "codex:sentry" }] }))).toBe("Import MCP server sentry");
    expect(actionDetails(act({ type: "chat_notify", gates: true, done: false }))).toEqual(["gates: on", "done: off"]);
    expect(actionDetails(act({ type: "issue", number: 2, status: "in_progress", note: "on it" }))).toEqual(["status: in_progress", "note: on it"]);
    expect(dryRunSummary({ status: "failed", error: "boom", nodes: [] })).toBe("failed: 0 nodes; boom");
  });
});

describe("Chat instructions", () => {
  it("finds the skills the instructions name", () => {
    expect(instructionSkills("- New pipeline: invoke the `interview-me` skill.\n- Reviews: `code-review-and-quality`, `interview-me`.")).toEqual([
      "interview-me",
      "code-review-and-quality",
    ]);
    expect(instructionSkills("no skills, `Not A Skill`")).toEqual([]);
  });
  it("enables Save and Reset", () => {
    expect(instructionsState("a", "a", "a")).toEqual({ dirty: false, canReset: false });
    expect(instructionsState("b", "a", "a")).toEqual({ dirty: true, canReset: true });
    expect(instructionsState("b", "b", "a")).toEqual({ dirty: false, canReset: true });
  });
  it("the card shows the new text", () => {
    expect(actionDetails(act({ type: "chat_instructions", text: "- a\n- b\n" }))).toEqual(["- a", "- b"]);
    expect(actionTitle(act({ type: "chat_instructions", text: "x" }))).toBe("Change the Chat instructions");
  });
});

describe("Chat engine actions in a browser (spec 006)", () => {
  const browser = () => {
    const f = fakeDeps();
    f.deps.macApp = () => false;
    return f;
  };
  it("restart, reveal and export go through the engine API, not the bridge", async () => {
    const { deps, calls } = browser();
    await applyAction(act({ type: "engine", op: "restart" }), deps);
    await applyAction(act({ type: "engine", op: "reveal", target: "pipelines" }), deps);
    await applyAction(act({ type: "engine", op: "export_reports" }), deps);
    expect(calls).toEqual(["restartEngine", 'reveal {"target":"pipelines"}', "exportReports"]);
  });
  it("backup saves the data folder zip, on its own click", async () => {
    const { deps, calls } = browser();
    const r = await applyAction(act({ type: "backup" }), deps);
    expect(calls).toEqual(["backup"]);
    expect(r.result).toContain("agentline-backup-1.zip");
    expect(actionTitle(act({ type: "backup" }))).toBe("Back up the data folder");
  });
  it("restore_backup needs the chosen .zip and is its own click", async () => {
    const { deps, calls } = browser();
    const a = act({ type: "restore_backup" });
    expect(cardInput(a)).toBe("file");
    expect(needsOwnClick(a)).toBe(true);
    expect(actionDetails(a).join(" ")).toContain("safety copy");
    await expect(applyAction(a, deps)).rejects.toThrow("backup .zip");
    const r = await applyAction(a, deps, { file: new Blob(["zip"]) });
    expect(calls).toEqual(["restoreBackup {}"]);
    expect(r.result).toContain("restarting");
  });
  it("setup_fix saves the value to the secrets file and checks the pipeline again", async () => {
    const { deps, calls } = browser();
    const token = act({ type: "setup_fix", pipeline: "ticket", name: "JIRA_API_TOKEN", label: "Jira API token", secret: true });
    expect(cardInput(token)).toBe("secret");
    expect(actionTitle(token)).toBe("Set the Jira API token for ticket");
    await expect(applyAction(token, deps)).rejects.toThrow("Jira API token");
    const r = await applyAction(token, deps, { value: " test-token " });
    expect(r.result).toBe("Saved the Jira API token. ticket is ready to run.");
    const site = act({ type: "setup_fix", pipeline: "ticket", name: "JIRA_BASE_URL", label: "Jira site address", secret: false, value: "https://example.atlassian.net" });
    expect(cardInput(site)).toBe(null); // the value came with it: nothing to type
    expect(cardInput(act({ type: "setup_fix", pipeline: "ticket", name: "JIRA_BASE_URL", secret: false }))).toBe("text");
    await applyAction(site, deps);
    expect(calls).toEqual([
      "putSecret JIRA_API_TOKEN test-token",
      "startInfo ticket",
      "putSecret JIRA_BASE_URL https://example.atlassian.net",
      "startInfo ticket",
    ]);
  });
  it("choose_folder takes the action's path or the card's input", async () => {
    const { deps, calls } = browser();
    const r = await applyAction(act({ type: "engine", op: "choose_folder", path: "/srv/p" }), deps);
    expect(r.result).toContain("/srv/p");
    await applyAction(act({ type: "engine", op: "choose_folder" }), deps, { value: " /typed " });
    expect(calls).toEqual(["setPipelinesDir /srv/p", "setPipelinesDir /typed"]);
    await expect(applyAction(act({ type: "engine", op: "choose_folder" }), deps)).rejects.toThrow("full path");
  });
  it("the Mac app keeps the native calls", async () => {
    const { deps, calls } = fakeDeps();
    await applyAction(act({ type: "engine", op: "export_reports" }), deps);
    await applyAction(act({ type: "engine", op: "reveal", target: "data" }), deps);
    expect(calls).toEqual(["native problems.export", "native finder.dataFolder"]);
  });
  it("incident seen marks the report seen", async () => {
    const { deps, calls } = fakeDeps();
    await applyAction(act({ type: "incident", op: "seen", id: "abc" }), deps);
    expect(calls).toEqual(["incidentSeen abc"]);
  });
});

describe("schedule cards", () => {
  const act = (a: Record<string, unknown>) => ({ issues: [], type: "schedule", pipeline: "digest", ...a }) as unknown as AssistantAction;

  it("set uses this computer's timezone for a new schedule and needs its own click", async () => {
    const { deps, calls } = fakeDeps();
    const a = act({ op: "set", cron: "0 8 * * *", input: { text: "The news" }, sentence: "Every day at 8:00 AM, your time" });
    expect(needsOwnClick(a)).toBe(true);
    expect(actionTitle(a)).toBe("Run digest on a schedule");
    expect(actionDetails(a)).toEqual([
      "Every day at 8:00 AM, your time",
      "text: The news",
      "runs start only while Agentline is open on this computer",
    ]);
    const r = await applyAction(a, deps);
    expect(r).toEqual({ changed: "pipelines", result: "Every day at 8:00 AM, UTC" });
    expect(calls).toEqual([
      "scheduleGet digest",
      `scheduleSet digest ${JSON.stringify({ cron: "0 8 * * *", timezone: browserZone(), input: { text: "The news" } })}`,
    ]);
  });

  it.each([
    ["pause", "Pause the schedule of digest", "schedulePause digest", "Paused"],
    ["resume", "Resume the schedule of digest", "scheduleResume digest", "Resumed"],
    ["clear", "Turn off the schedule of digest", "scheduleClear digest", "Turned off"],
  ])("%s", async (op, title, call, result) => {
    const { deps, calls } = fakeDeps();
    expect(actionTitle(act({ op }))).toBe(title);
    expect((await applyAction(act({ op }), deps)).result).toBe(result);
    expect(calls).toEqual([call]);
  });
});

describe("the Chat's files", () => {
  const user = (name: string) => ({ role: "user" as const, content: "x", files: [{ name, text: "t", words: 1 }] });
  it("are those of the message before the card", () => {
    const ms = [user("a"), { role: "assistant" as const, content: "" }, user("b"), { role: "assistant" as const, content: "" }];
    expect(filesFor(ms, 1)[0].name).toBe("a");
    expect(filesFor(ms, 3)[0].name).toBe("b");
  });
  it("are never handed on in part, or when there are none", async () => {
    const { deps, calls } = fakeDeps();
    const run = (chatFiles: ApplyDeps["chatFiles"]) => applyAction({ type: "start_run", pipeline: "p", files: true, issues: [] }, { ...deps, chatFiles });
    await expect(run(() => [{ name: "long.pdf", text: "t", words: 1, cut: true }])).rejects.toThrow("Only the start of long.pdf");
    await expect(run(() => [])).rejects.toThrow("no file in this chat");
    expect(calls).toEqual([]);
  });
});
