# Phase 69: rc.1 review fixes in the engine

Approach: Direct (user asked to proceed without approval; triage: Lane 2 by Q1+Q4 override, review findings act as the spec)

The peer review of 1.0.0-rc.1 found engine problems (its Bugs 1, 2, 3, 6, 9, 12 and the
Postgres status). This phase fixes them in `src/agentline/` and `tests/`, plus the docs named
below. The web UI (phase 70) and the Needs-setup / restore / guide work (phase 71) run in
parallel; the API values they rely on are listed in §1.

## 1. Rejected is its own outcome (review Bug 1)

A person's Reject at an approval step used to end the gate and the run `dead`, which then
showed "Failed", opened a Problem titled "...: dead" and started paid AI triage.

**New status value, exactly `rejected`, for both runs and executions (nodes):**

- `RunStatus.REJECTED = "rejected"`, `ExecStatus.REJECTED = "rejected"` (`states.py`).
- Transitions: `waiting -> rejected` (the gate), `rejected -> ready` (retry asks again).
  `rejected -> cancelled` is not allowed: it is terminal (`TERMINAL_RUN`, `TERMINAL_EXEC`).
  `waiting -> dead` stays allowed (no caller uses it now).
- `derive_run_status`: any `dead` execution -> `dead`; else any `rejected` -> `rejected`
  (before needs-review / running / waiting). The gate's successors are never created, as on
  the old dead path.
- `Scheduler.reject` moves the gate to `rejected`; `retry_run` retries `dead` and `rejected`
  executions (so `agentline runs retry`, `POST /api/runs/{id}/retry` and the Chat's `retry`
  ask again).
- The gate's `error` and the run's `error` are **`Rejected by <who>`** or
  **`Rejected by <who>: <comment>`** (the run's error has no `node#1:` prefix for this case).

**API (for the web agent):**

| Where | Field | Value |
|---|---|---|
| `GET /api/runs`, `GET /api/runs/{id}` `.run` | `status` | `"rejected"` |
| same | `terminal` | `true` |
| same | `error` | `"Rejected by alice: too long"` (who, then the comment if any) |
| `GET /api/runs/{id}` `.executions[]` (the gate) | `status` | `"rejected"`, `error` as above, `finished_at` set |
| `GET /api/runs/{id}` `.node_counts[node]` | `rejected` | `1` for a rejected gate (key present only then; never counted in `failed`) |
| `GET /api/runs?status=rejected` | filter | works (status is plain text) |
| `GET /api/insights` `.pipelines[]` | `rejected` | count of rejected runs; `success_rate` = done / (runs - rejected) |
| `GET /api/insights` `.by_day[]` | `rejected` | count; `failed` no longer includes them |

**Consumers, each decided:**

| Module | Before | Now |
|---|---|---|
| `triage.py` (`FAILED_EXEC/RUN = dead, needs-review`) | rejection was `dead`: triaged | `rejected` isn't in the lists: no triage, no App report, no GitHub report |
| `issues.py` (`FAILED_RUN_STATUSES`) | Problem "...: dead" | no Problem |
| `review.py` | rejection was a signal (`_trouble`) and a dead run waited for triage | `rejected` runs are reviewable (`REVIEWED_RUN`) but a rejection adds no trouble and isn't a signal; listed under `gate_rejections` as evidence only; triage wait only for `dead` and only when `[background] triage` is on |
| `metrics.py` | counted as dead / failed | own `rejected` counts, out of the success rate; `rejections` counts `rejected` gates and old dead ones whose error says "rejected by" |
| `fixit.py`, `probe.py` | `dead` executions are failures | unchanged lists: a `rejected` gate isn't sent to "Fix with Chat" text or probes |
| `chatlink/service.py` | "❌ ... dead" with Retry / Fix it | "🚫 <flow> run <id>: Rejected by <who>: <reason>", 👍/👎 only, sent with the **done** notification preference (run outcomes) |
| `runchat.py` | a dead note "<node> failed: ..." | note kind `rejected`: "<node>: Rejected by ..." and "The run is rejected." |
| `telemetry.py` | — | finished includes `rejected`; OTLP status code 1 (ok), not 2 (error) |
| `feedback.py`, `dryrun.py`, `cli/view.py`, `cli/commands.py`, `sources/kafka.py` | — | `rejected` treated as finished / terminal; `agentline run --wait` exits 1 for rejected (as for dead and cancelled); `runs show` offers `agentline runs retry` |
| `api/runs.py` | — | `terminal` comes from `TERMINAL_RUN` (includes rejected); `node_counts` as above |
| `worker.py`, `preflight.py`, `jobs.py`, `incidents.py`, `runreport.py` | no status logic about dead | unchanged (`runreport` prints the status as is) |
| `assistant.py` (Chat guide) | "a failed run (dead / needs-review)" | adds: a `rejected` run isn't a failure; retry asks again |

**Ledger:** status is plain `TEXT` in both SQLite and Postgres, with no CHECK constraint and
no partial index on a status value (the `runs_status` and `executions_claim` indexes cover any
value). No migration and no data rewrite: old rejections stay `dead` (with the old error
text "gate X rejected by Y"). `tests/pipeline/test_rejected.py::
test_an_old_database_with_dead_rejections_still_reads` turns a new rejection back into the old
form in the file, reopens it, and checks it reads, lists, counts as a rejection in Insights and
retries.

## 2. Background AI is opt-in and honestly capped (review Bug 3, plan item 11)

- `[background] triage` defaults to **false** (`jobs.DEFAULTS`); an install with no
  `[background] triage` key gets off. Reviews were already off. Nothing is rewritten in
  existing settings files: an explicit `triage = true` stays on.
- Configuration failures are still classified locally, at no cost, with triage off: the triage
  loop always looks for failures; with triage off it records only local verdicts and leaves the
  rest alone (`triage.enqueue(..., model=False)`). Failures passed over while off are not
  triaged later when it is turned on.
- `[background] job_timeout_s` defaults to **180 s** (was 600); probes get 3x. The 60 s
  per-model-request timeout (`AGENTLINE_MODEL_TIMEOUT`) is unchanged.
- **Metering:** every model call a job makes (`assistant._ask`, which triage, reviews and the
  advisor use, and a probe's node replay) reports to the job's `jobs.Meter` through a
  contextvar: `call_started(estimate)` before, `call_ended(handle, cost)` after. A job's
  recorded cost is `max(handler's cost, calls' reported costs) + estimates of calls that never
  returned`. A call that times out, is cancelled, or fails without reporting a cost keeps its
  estimate; then the job row's `result` has `cost_estimated: true` (and the API's job dict has
  `cost_estimated`). An error before any model was reached (a config error, a missing
  program) costs 0.
- **Estimate** (`jobs.estimate_call_usd`): prompt characters / 3 as input tokens plus 4,000
  output tokens per turn at the model's price (`with:` params or `[pricing]`), times 4 turns for
  a CLI harness; $0.30 per call when no price is known; 0 for `:free` models.
- **Budget:** before a background job starts, today's recorded job costs (estimates included)
  plus the estimates of calls background jobs have open right now must be under
  `daily_budget_usd`. A cancelled running job also records what it spent so far.

## 3. Engine messages use the current page names (review Bug 12, B9)

"Settings → Harnesses" became "Settings → AI tools" (the web tab label) in `preflight.py`,
`triage.py`, `agents.py`, `setup.py`, `api/setup.py`, `vision.py`, `assistant.py` comments and
the two templates; "Settings > Chat" became "Settings > Chat apps" (`chatlink/`,
`api/settings.py`); the Images setting is "Settings > Chat apps > Chat uses > Images". Sentences
that pointed there now say "AI tool" instead of "harness". `tests/test_page_names.py` reads the
tab labels from `web/src/components/Settings.tsx` and fails if an engine string names a
retired page (Harnesses, Agents, Model sources, Keys, a bare Chat) or a page that isn't a tab.
The `harness 'x' isn't set up` error text is kept (triage matches it, and old ledgers have it).

## 4. `serve` keeps its files in the data folder (review Bug 2)

`agentline serve` with no `--config`, no `$AGENTLINE_CONFIG` and no `--pipelines` uses
`<home>/agentline.toml` and `<home>/pipelines` (`paths.config_file()`, new
`paths.pipelines_dir()`; `pipelines` added to `paths.LAYOUT`, backed up). If the current
folder has an `agentline.toml` (a developer's checkout), that one and `./pipelines` are used as
before. `serve` prints which on stderr at start:
`serve: settings: <path> (found in the current folder); pipelines: <path>`. Other commands keep
their old defaults (the current folder); `--config` / `--pipelines` always win. The Mac app is
unaffected (it passes `--pipelines` and `AGENTLINE_CONFIG`). Tests:
`tests/cli/test_serve_defaults.py`.

## 5. A too-new database prints one line (review Bug 9)

`LedgerVersionError(where, found, known)` (SQLite and Postgres) reads:
"This data was made by a newer Agentline (schema N); this version understands up to M. Install
the newer version or restore a backup. Nothing was changed (<database>)." The CLI's `main`
prints it alone, without a traceback, and exits 1; `serve` goes through the same path.
Tests: `tests/cli/test_too_new_db.py`.

## 6. Nested transactions on one thread (review Bug 6, A8)

`SqliteLedger.read()` inside a `tx()` (or another `read()`) on the same thread reuses that
transaction and sees its uncommitted writes. `tx()` inside `tx()` is a SAVEPOINT (an error rolls
back only the inner work; the outer commit commits both). `tx()` inside `read()` raises
`RuntimeError("can't write inside ledger.read(); use ledger.tx()")`. Postgres is unchanged.
Tests: `tests/ledger/test_sqlite_nested.py`.

## 7. Postgres is experimental

README, the user guide (§11 Your data) and `examples/agentline.toml` say: "Postgres is
experimental and untested against a real server; SQLite is the supported store for 1.0."
`ledger_from_url` logs that line as a warning once per process for a Postgres URL. No code
was removed.

## Docs touched outside the engine

`README.md` (one line), `docs/user-guide.md` (§4 Reject, §9 background AI off by default and
estimates, §11 one bullet; the restore section was left to phase 71), `examples/agentline.toml`
(header comment), `CHANGELOG.md` (Unreleased).

## Not done here

- The web UI still has to show `rejected` (neutral "Rejected" with who and why, no "Fix with
  Chat", Pipelines card wording) and use the new Insights counts: phase 70.
- Costs of estimated calls are recorded on the job only, not added to the run's cost.
- `waiting -> dead` remains an allowed transition with no caller.
