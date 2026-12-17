# Phase 73: restore hardening, golden-path browser test, OpenRouter default, cleanups

Approach: Direct (user asked to proceed without approval; peer-review findings act as the spec)

Findings from the round-2 peer review (rc.1, phases 69-71): N6 (a crafted backup chains a
restore, no decompressed-size cap), must-fix 1 (no golden-path UI test in CI), and the minor
items "OpenRouter prefers the free model", "ARCHITECTURE.md says Phase 0" and "dead
`SettingsLogic.swift`". A parallel phase 72 handles Problems/triage wording, preflight
placeholders, retry after reject and the setup forms; this phase stays out of those files.

## 1. Restore hardening (`backup.py`)

- Entries under `home/` that belong to a running engine are skipped on restore (the
  `_SKIP_TOP` names `create()` already leaves out: `restore-pending/`, `restore-result.json`,
  locks, the run marker, mirrors, worktrees, probes). A crafted zip with
  `home/restore-pending/backup.zip` restores its data but stages nothing for the next start;
  a forged `restore-result.json` never replaces the real one. The result's notes say how many
  were skipped.
- Zip-bomb guard: `MAX_ENTRIES` (200 000), `MAX_FILE_BYTES` (8 GiB), `MAX_TOTAL_BYTES` (32 GiB).
  `_safe_members` checks the declared sizes (so `check_zip` refuses before `testzip` reads
  anything, and nothing is staged); `_Budget` counts the bytes actually written while
  unzipping and stops past either cap. A refused restore removes its staging folder and leaves
  the data folder as it was. The traversal checks are unchanged (plus an empty name).
- The staging and safety-copy folders get a `-2`, `-3` suffix when the same-second name exists.
- Tests (`tests/test_backup.py`): chained restore, same-second restores, too many entries,
  bombs by declared size (one file, many files), bytes counted whatever the zip declares.

## 2. Golden-path browser test (`web/e2e/`, `npm run test:e2e`, CI job `e2e`)

- Playwright (`@playwright/test`, Chromium only). `global-setup.ts` starts
  `e2e/fake_llm.py` (an OpenAI-compatible stand-in: `/models`, `/chat/completions` answering a
  fixed summary as JSON, schema-complete), writes a temp `AGENTLINE_HOME/agentline.toml` that
  points the built-in `openrouter` source at it, and runs `.venv/bin/agentline serve` on a free
  port with `OPENROUTER_API_KEY=test-key-not-real`, triage/review/advisor/run-chat/telemetry
  off, `AGENTLINE_WEB_DIST=web/dist`, and a PATH without folders holding `claude`, `codex`,
  `aider`, `opencode` or `hermes` (so a developer's machine looks like CI). It reads the
  `#token=` link from serve's output; the teardown stops both processes and removes the folder
  (`AGENTLINE_E2E_KEEP=1` keeps it).
- `golden-path.spec.ts`: sign in with the link, setup Continue → "You're connected" with
  `Built-in with haiku-openrouter`, gallery → Summarize and approve → Create, Start run with
  text, Approve, the Result shows title, summary, key points and actions; then a second run
  rejected with a reason shows **Rejected** and the reason, `/api/issues` is empty and the runs
  are `done` + `rejected`. Every step waits for the state it asserts (no sleeps).
- Needs `npm run build` and `uv sync --extra server` first (the CI job does both).

## 3. OpenRouter default model

- New built-in model `haiku-openrouter` (`anthropic/claude-haiku-5.5` on OpenRouter, $0.10 /
  $0.50 per Mtok, checked against OpenRouter's model list on 2026-12-16). It is the built-in
  harness's default model (was `free`) and first in `setup.PREFERRED_MODELS`; `free` is last.
- `list_models` marks `recommended` (built-in priced models of that source) and sorts
  recommended first, free last (was free first). Add models shows a "recommended" badge and
  labels free models "free, may be slow or rate-limited"; the Models page's free badge has the
  same tooltip; source hints say so too.

## 4. Cleanups

- ARCHITECTURE.md's status line describes the release candidate and where the current state
  lives.
- `macos/Sources/AgentlineCore/SettingsLogic.swift` and its tests removed (nothing used them
  since the native Settings screens were retired in phase 20). `swift build` and `swift test`
  pass.
