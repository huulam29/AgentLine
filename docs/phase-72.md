Approach: Direct (user asked to proceed without approval; peer-review findings act as the spec)

# Phase 72: plain Problems, honest "Ready", Try again after Reject

Fixes from the round-2 peer review (rc2-peer-review.md: N1, N2, N3, N4, N5, N7, N8, N9). The
restore hardening (N6), golden-path UI test, OpenRouter default model, ARCHITECTURE.md header and
`SettingsLogic.swift` are phase 73.

## 1. Problems speak plain words

- `words.py` (new): the engine's copy of `web/src/lib/words.ts`: `status_word` ("dead" ->
  "failed"), `pipeline_title`, `plain_error`, `failure_summary` (the local config-failure
  classification `triage.classify_locally` first, else the error in plain words; a missing
  folder or file has its own sentence) and `run_problem_title`.
- `issues.sync` titles a failed run "My nightly tests failed at step tests" ("... needs your
  review" for needs-review) and stores `summary` next to the raw `detail`. An issue with the old
  "Run r… of x: dead" title is retitled on the next sync; the web also rewrites such titles.
- Problems shows the summary under the title; the raw error is under a **Technical details**
  fold. "Open run r01…" became "Open the run" (id in the tooltip).
- Triage panel (`Triage.tsx`, `lib/triage.ts triageIntro / autoTriageOn`): reads `GET
  /api/background`. With automatic triage off (switch, $0 budget, or `AGENTLINE_TRIAGE=off`) it
  says so, offers **Triage this failure** (one interactive job, counted against the run's
  budget) and links to Settings > General to turn it on. It only says "triaged automatically"
  when that is true.
- Chat apps: the failure notice is "❌ <title> (run <id>)" plus the summary (no ": dead"). Run
  chat notes end with "The run failed." / "The run was rejected." instead of "The run is dead.".
  The CLI's `agentline issues list` prints the new titles.

## 2. "Ready" means ready (preflight, kind `value` / `program`)

`preflight.check` now also checks the pipeline's own values (`_values_issues`, `_example_lines`):

| Check | Fix action |
|---|---|
| a `with:` string holding `change-me` (any case, `-`/`_`/space) | `editor` with `field` |
| a `# change me` line still holding an old template example (`OPS-1`, `/srv/checkouts/app`) | `editor` with `field` |
| a required `with:` value written empty (`shell.run cmd`, `jira.comment key/body`, `jira.get_ticket key`, `env.* env`) | `editor` with `field` |
| a shell step's literal absolute `cwd` that isn't a folder here | `editor` with `field: cwd` |
| the program a shell step starts (first word; not templated, built-in or a path) not on PATH | `check` |
| an `env.deploy` / `env.test` environment missing from agentline.toml | `check` |

Per template: **nightly-tests** now ships `cwd: change-me` and `key: CHANGE-ME` (marked "change
me"), so it needs setup until both are filled in (plus `make` must exist); **pr-review** needs
`gh` installed; **ticket-to-eod** needs `[environments.eod]` (plus Jira, GitHub, Claude Code as
before); **feature-factory**, **helpdesk**, **summarize-and-approve** have no placeholders (their
values come from the run's input). Docker for container workspaces is not checked (left).

The run start refuses the same way (same `check`). The gallery card says "Needs ... and your own
values" (`api/templates.readiness`), and the created pipeline's card / editor badge say Needs
setup from the same preflight. The editor fix names the value ("Select the step "tests" and
change cwd in the inspector").

## 3. Try again with this feedback

- `tryagain.py` (new), `POST /api/runs/{id}/try-again {feedback?}`: only for a `rejected` run.
  Starts a NEW run with the same payload plus `feedback` (what the person typed, else the
  rejection's reason from the audit log, else a "rejected without a reason" line). A second try
  keeps the earlier feedback ("…\n\nThen: …"). Refused like any start when setup is missing
  (409). Non-object payloads are refused.
- Prompts read it as `{{#payload.feedback?}}...{{payload.feedback}}...{{/payload.feedback?}}`, so
  a first run renders nothing. `feedback` is never listed in the Start run form
  (`start.payload_fields`). Updated: summarize-and-approve, helpdesk (plan), feature-factory
  (spec writer). The user guide documents it.
- Run view: the rejection banner has **Try again with this feedback**, a small form prefilled
  with the reason, **Start a new run**; it opens the new run.
- The engine retry is unchanged. It is not shown for rejected runs in the GUI, so there was no
  button to relabel; the Chat guide calls it asking "the same step again without changes".
- Chat parity: action `try_again {run, feedback?}` (`assistant.py` ACTION_TYPES, `_check_one`,
  GUIDE, `lib/assistant.ts`, docs/phase-25.md row).
- Chat apps: a rejection notice gets a **Try again with this feedback** button and a
  `/again <run> [feedback]` hint; `/again` is a command.

## 4. Open run page refreshes after the run ends

`lib/runs.ts pollDelay`: the run view reads its run every 2 s while live and every 10 s once
ended, so a retry from the Chat, CLI or a chat app shows up; a change it sees still fires the
`runs-changed` signal for the list and badges.

## 5. Setup forms

After a failed **Test connection** the Save button reads **Save anyway** and the message adds
"The connection test failed. Save anyway?" (`lib/setupFix.ts saveAfterTest`; Fix forms and the
MCP dialog). Changing a value clears it. The message line and field help keep their space, so
nothing moves under the pointer.

## 6. Copy

- Insights intro: one article, rejected runs named (`lib/feedback.ts insightsIntro`).
- Approve toast: reads the run after approving: "The run is done." when it ended, "The run goes
  on." only while it still runs, nothing when unknown (`lib/live.ts decisionToast`). No other
  status-dependent sentences found (grep of "goes on", "still running", "The run is").

## Verified in the browser (scratch data folder, port 8794)

Gallery: "Needs Jira and your own values"; nightly-tests editor Needs setup lists cwd, Jira and
key with Fix items; Connect Jira with a fake local address: test failed, Save anyway. Problems:
"My nightly tests failed at step tests", the plain sentence, Technical details folded, triage
"Automatic triage is off …" with Triage this failure and the settings link. Starter: rejected
with a reason, Try again with this feedback started run #2 whose summary followed the feedback
(payload had `feedback`); approving it toasted "The run is done."; a retry made with curl while
run #1's page was open showed Waiting within 10 s. Two real AI runs.
