# Phase 65: one queue for background AI, with a daily budget and switches

Approach: Direct (user asked to proceed without approval)

Architecture findings A6/A7. `agentline serve` ran failure triage, run reviews, the effect
advisor and run chat as separate loops. Each one called the Chat's model with its own polling and
concurrency, there was no shared spending cap, and the loops took their dependencies from the web
server's `server.state`. One user watched automatic triage sit "running" for minutes, then paid
for a diagnosis they never asked for.

## What changed

### The queue (`src/agentline/jobs.py`, ledger schema version 2)
- **Migration 2** adds a `jobs` table: `id, kind, subject, status, dedupe_key UNIQUE, payload,
  interactive, attempts, max_attempts, owner, lease_expires, cost_usd, error, result,
  created/started/finished/updated_at`. It goes in `MIGRATIONS` in both `ledger/sqlite.py` and
  `ledger/postgres.py` (built on phase 61). SQLite makes a `<db>.v1-backup-…` copy before it
  upgrades. The `Job` dataclass is in `ledger/base.py`, with the new `LedgerTx` ops:
  `insert_job` (returns False on a dedupe hit), `get_job`, `get_job_by_dedupe`,
  `update_job(expect_status=)`, `list_jobs`, `claim_job` (interactive first, then oldest),
  `expired_jobs`, `job_cost_since`, `prune_jobs`. The contract suite covers them all.
- **Statuses** are queued, running, done, failed, cancelled and skipped. `error` holds the plain
  reason a person reads (the API also shows it as `reason`).
- **`JobRunner`** gets an explicit `Deps(app, files, issues, incidents, triage_store,
  review_store, runchat)`. `create_server` builds it once, as `server.state.jobs`. `serve` runs
  `runner.run(stop)` and hands the runner to the loops and the advisor, so no loop reads
  `server.state` any more.
  - It runs at most `[background] concurrency` jobs at a time (default 1). Each job has a
    timeout: `job_timeout_s`, default 600 s, or 3× that for probes. Triage keeps its own 180 s
    model timeout inside that.
  - A lease of 30 s is renewed every poll. When a job's lease runs out (its engine died), the job
    is queued again if it has attempts left (2 by default). Otherwise it fails with
    "Interrupted…", and that reason is written to its record. A clean stop puts running jobs back
    in the queue without using up an attempt. Nothing stays "running" after a restart.
  - Finished jobs older than 30 days are pruned when the runner starts.
- **Inline calls** (`runner.call`) take the same slots, ahead of queued work, and are recorded as
  jobs:
  - the advisor, as a background job: it counts against the daily budget, and when it can't run,
    the effect stops for a person with the reason;
  - run chat replies (`RunChatLoop(app, files, runner)`), as interactive jobs;
  - clicks on Triage, Review and Probe (`POST /api/triage`, `/api/reviews`,
    `/api/reviews/{id}/probe`), as interactive jobs. A runner timeout answers 504.

  Interactive jobs never count against the daily budget.

### The loops only enqueue
- **Triage** (`run_triage_loop(..., runner=)`): a configuration failure is still classified
  locally at once (`classify_locally`, no model). Any other failure becomes a `triage` job with
  the dedupe key `triage:<failure key>`. Its record is saved as `running` + `queued: true`, so the
  run view shows "Triage queued", and it is never marked stale while it waits (up to a day). The
  job's handler calls `triage.triage(..., force=True)`, so results, records and APIs are
  unchanged.
- **Reviews** (`run_review_loop(..., runner=)`): runs are queued as `review` jobs, keyed
  `review:<run>`, or `review:<run>:feedback<id>` for feedback. A finished review queues `probe`
  jobs for its best proposals. `follow_up` (no model call) stays in the loop.
- Without a `runner` (tests, the old call sites), each loop runs a private runner, so a loop
  still works on its own.

### Spending and consent: `[background]` in agentline.toml
```toml
[background]
daily_budget_usd = 1.0   # per UTC day, background jobs only; 0 = paid background AI off
triage = true            # automatic failure triage
reviews = false          # automatic reviews of runs with signals
# concurrency = 1, job_timeout_s = 600 (no UI)
```
- When the budget is used up, a job is `skipped` with a plain reason ("Today's background AI
  budget is used up ($0.60 of $0.50)…"). The reason is written where the result would appear:
  the triage or review record (already shown as "Triage skipped" / "Review skipped" with the
  error), the probe on its card, or the advisor's needs-review detail.
- `costs.background_spent(app)` is today's total (`costs.report` adds `background_today_usd`).
  Background costs still count for their runs through `add_cost`, as before.
- **Reviews are off by default for 1.0.** A run is still reviewed when someone asks (run view,
  Chat) or after negative feedback (`[review] on_feedback`). Old configs: with no
  `[background] reviews`, an explicit `[review] auto = "signals" | "all"` keeps automatic reviews
  on. `[review] auto = "off"` still turns off everything automatic.
- `AGENTLINE_TRIAGE=off`, `AGENTLINE_REVIEW=off` and `AGENTLINE_ADVISOR=off` still keep the loops
  and the advisor out (checked where `serve` starts them).

### API, UI, Chat
- `GET /api/jobs?limit=&status=` returns `{jobs, background}`.
  `POST /api/jobs/{id}/cancel` returns `{job}` (404 when there is none). Cancelling writes
  "Cancelled in Settings → General." into the record.
- `GET /api/background` returns the settings, `spent_today_usd` and `env_off`.
  `PUT /api/background {daily_budget_usd?, triage?, reviews?}` changes them.
- Web: `components/BackgroundAI.tsx` (budget, the two switches, the recent jobs with Cancel),
  mounted in Settings → General after Telemetry (`SettingsExtra.tsx`); `lib/jobs.ts`. Queued
  triage and reviews show as "Triage queued" / "Review queued" (`lib/triage.ts`,
  `lib/review.ts`).
- Chat parity: the actions are `background` (daily_budget_usd, triage, reviews) and
  `background_job` (op cancel, id). LIVE STATE has a BACKGROUND AI section with the waiting and
  running jobs. Both have rows in docs/phase-25.md.

## Tests (fakes only)
- `tests/ai/test_jobs.py` covers:
  - dedupe, also after a job is done;
  - the concurrency limit (1 and 2);
  - a timeout fails the job with a reason, and the reason is written back;
  - a used-up budget skips with the reason, and a zero budget turns paid background AI off;
  - a crash mid-job is queued again, and fails once it is out of attempts;
  - a stop mid-job leaves it queued;
  - cancelling a queued job and a running one;
  - inline calls go first and stay out of the budget;
  - inline timeouts and failures;
  - the advisor is skipped by the budget and the effect goes to a person;
  - settings, old keys and saving; the env switches; the API.
- `tests/ai/test_triage.py`: the loop queues triage and the runner does it (record, job, cost);
  queued records aren't stale; the budget skip is written to the record; `triage = false` queues
  nothing; configuration failures are handled without a job.
- `tests/ai/test_review.py`: automatic reviews are off by default. The existing loop test now
  sets `[background] reviews = true`, and its outcome is unchanged.
- `tests/ledger`: a contract test for the job ops on both backends, and migration 2 on a
  version-1 database (data kept, backup made, the backup still at version 1). The schema tests
  now build their own "version 2" on `MIGRATIONS[:1]`.
- `web/src/lib/jobs.test.ts`.
- Results: `uv run pytest -q`, ruff, the web checks (tsc, vitest, build) and
  `demo.chaos --target pipeline --jobs 20 --expect-clean` all pass.

## Files outside the stated scope
- `src/agentline/assistant.py` (Chat actions + LIVE STATE), `api/triage.py`,
  `api/reviews.py`, `api/server.py`, `api/dev.py`
- `web/src/lib/assistant.ts`, `lib/triage.ts`, `lib/review.ts`, `components/SettingsExtra.tsx`
  (two lines)
- `docs/phase-25.md`
- `web/src/styles.css`: after merging `main`, `.setup-done {` was left unclosed (the phase 64/66
  merge), which broke `npm run build`. Added the missing `}`.

## Not done / limits
- The budget is checked before a job starts. A single job can go past it; the next ones are
  skipped.
- Postgres job ops were not run against a real server (contract tests skip without
  `AGENTLINE_PG_DSN`).
- Concurrency 1 means a run chat reply or an advisor call waits while a background job is
  running, for up to its timeout.
- No styling was added for the Background AI list (it uses existing classes).
