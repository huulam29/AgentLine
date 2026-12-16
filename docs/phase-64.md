# Phase 64: setup is not validity (preflight)

Approach: Direct (user asked to proceed without approval).

Release review finding A1 and bug B6. A pipeline that was fine on one Mac was "invalid" on
another: `agents.resolve()` raised during validation and compile when a harness wasn't set up,
so the file was dropped from the pipeline list ("No pipelines loaded"). Meanwhile a run whose
integration settings were missing (e.g. `JIRA_BASE_URL` for `jira.*`) started anyway and died
mid-run.

## Two kinds of checks

- **Structure** (`pipeline/validate.py`, unchanged rules): graph, node types, fields, templates,
  data flow, edges, loops, gates on deploy-class nodes, skills names, schedules, an LLM router's
  labels and that it names a model at all. Only these make a pipeline invalid; `load_pipeline`,
  `build_pipeline`, the editor's `issues`, `agentline validate` and live reload use them.
- **Setup** (`src/agentline/preflight.py`, new): whether this computer can run it.
  - each agent / chat step's harness is set up, its runner is registered and its program is
    installed (`shutil.which`);
  - its model resolves and fits the harness, and the model's source is ready
    (`readiness.provider_ready`: key set, Claude login signed in, local server answering);
  - LLM routers' models, the same way; the pipeline's `defaults:` (reported once, not per step);
  - MCP servers a step names exist, its harness can use MCP, and an enabled server's `${KEY}`s
    are set;
  - integration settings an action or wait reads: `jira.*` needs `JIRA_BASE_URL`, `JIRA_EMAIL`,
    `JIRA_API_TOKEN`; `github.*` and the `github.review` wait need `GITHUB_TOKEN`. Only checked
    when the registered action uses the real client factory (`JiraClient.from_env`,
    `GitHubClient.from_env`), so a test or plugin with its own client isn't refused.

  Each issue is `{node, kind, message, fix}` (kind: harness | program | model | key | mcp |
  integration), sentences naming the exact setting, e.g. "Step 'implement' uses Claude Code,
  which isn't added." / "Settings → Harnesses → Add Claude Code (it runs the 'claude' program,
  which must be installed on this computer)." `detail` keeps the technical text.

- Phase 62's `readiness` flag is generalized, not duplicated: `validate_spec` / `check_spec`
  default to `readiness=False` now, and `readiness=True` adds the preflight issues as `Issue`s
  (message = the technical text, hint = the fix). The old per-node `ai_choice` / `defaults` /
  `mcp` readiness code in the validator is gone; preflight is the one place.
- `compile_pipeline` no longer resolves eagerly in a way that can fail: an agent step or LLM
  router whose choice doesn't resolve compiles to a handler that fails with that message
  (`PermanentError`), so the graph loads. Preflight stops starts before that happens; it only
  matters if settings change under a running run. The graph keeps `meta["config"]` and
  `meta["registry"]`, so a start is checked against what the engine runs.

## Where it shows

- `GET /api/pipelines`: each item gains `setup: {status: ready | needs_setup, issues}` (null
  when the file doesn't parse). `issues` (the count) is structural only.
- `GET /api/pipelines/{name}`: `setup` at the top and in `model.setup`; PUT source / model and
  `POST /validate` return it in `model`. Bundle import returns `setup` too.
- `GET /api/pipelines/{name}/preflight` (new): `{name, pipeline, valid, structure_issues,
  status: ready | needs_setup | invalid, issues}`. It is declared before
  `GET /pipelines/{name:path}` (which would match it); a pipeline file named `preflight.yaml`
  still opens through the old route.
- `GET /api/runs/start-info` gains `setup`.
- Pipelines that need setup are no longer dropped by `LivePipelines` / `CliEnv.pipelines` /
  serve; only structurally invalid files are skipped (and still show their error in
  `live.last["problems"]` and the editor list).

## Starting runs

One shared gate, `preflight.for_flow(app, flow)`:

| Start | On needs_setup |
|---|---|
| `POST /api/runs` (Studio, the Chat's `start_run` via the web) | 409 `{detail: {message, pipeline, issues: [sentence], setup}}`; no run |
| `agentline run` | prints the issues to stderr, exit 1; no run |
| chat apps `/run` | "Couldn't start X: X needs setup …" with each fix; no run |
| Jira webhook | no run; `200 {status: needs_setup, pipelines}` (or `needs_setup` beside accepted runs); one Problem |
| Jira poll | no run; the assignment is found again on a later poll (`since` doesn't move); one Problem |
| schedule | that fire time is skipped (cursor moves, no catch-up storm); one Problem |
| Kafka source | consumes nothing (no offsets move) and rechecks every 5 s; one Problem when it stops being ready |

The Problem is an `IssueStore` issue with source `{kind: "setup", ref: <pipeline>}`, created
once and counted (`occurrences`) after, reopened if it was marked fixed and happens again
(`IssueStore.ensure`). Its "Fix this" request opens the pipeline (`fixit.for_issue`). A log
warning is written when it is created or reopened, not per event.

`App.submit` itself is not gated (core layering: `app` imports no product feature; demos,
dry runs and tests submit directly).

## Chat parity

No new user action, so no new Chat action. LIVE STATE (`assistant.gather_live`) gains
`setup` per loaded pipeline and a "NEEDS SETUP" block with the fixes; `_check_one` refuses a
`start_run` for such a pipeline with the same sentences, and the web's start call gets the 409.

## Web

- `web/src/components/Preflight.tsx` (new): `PreflightIssues` (the list with fixes) and
  `SetupBadge` (`<Status s="needs-review">Needs setup</Status>` that opens the list; nothing
  when ready). Styles in `styles.css` from theme tokens only.
- `StartRun.tsx`: when `start-info.setup` needs setup, the list replaces the input form and
  Start is disabled.
- `Editor.tsx`: `SetupBadge` next to the valid / N issues badge.
- `types.ts`: `PreflightIssue`, `PreflightStatus` (named so to avoid the first-run
  `SetupStatus`), `setup` on `StartInfo`, `Model`, `PipelineSummary`.

## Tests

- New `tests/test_preflight.py`: a `harness: claude-code` pipeline on a builtin-only install
  loads, lists as needs_setup with the plain fix, has `/preflight`, dry-runs, refuses to start
  (409) and creates no run; a jira.* pipeline without the Jira settings is refused naming
  `JIRA_BASE_URL`, and starts once they are set; three Jira webhooks and three schedule ticks
  create no run and one Problem; a structurally invalid pipeline is still rejected and still
  listed with its issues; `agentline run` refuses; Kafka consumes nothing; the Chat's LIVE
  STATE and `start_run` check.
- `tests/test_clean_install.py`: every packaged template is valid and loads;
  `ticket-to-eod` and `feature-factory` are needs_setup with the Claude Code fix.
- Updated for the split: test_llm_pipelines, test_mcp (`readiness=True`), test_editor,
  test_bundles, test_runchat (start-info `setup`), test_dryrun (build succeeds), test_live
  (a broken edit is now a structural one).

## Decisions

- A **disabled** MCP server doesn't make a pipeline need setup: phase 25 made "off" mean the
  step runs without it (`notes.mcp_disabled`). An unknown server, or an enabled one with a key
  missing, does.
- `agentline validate` reports structure only. Printing setup there would touch
  `cli/commands.py` beyond `run` (another phase owns it).
- The Kafka source pauses by not polling. A real broker rebalances after
  `max.poll.interval.ms`; nothing is lost (uncommitted messages are redelivered).

## Files outside the listed scope

`src/agentline/bundle.py`, `api/bundles.py` (`setup` in the import result), `fixit.py` (a
setup Problem opens its pipeline), `sources/kafka.py`, `sources/jira_poll.py`, `schedules.py`,
`chatlink/service.py` (`/run` only), `cli/commands.py` (`cmd_run` only).

## Not done

- No real Kafka broker, Jira or GitHub tried; fakes only.
- The Settings pages don't link back to the Problem; the fix sentences name the page.
