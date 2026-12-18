# Phase 76: a run waiting for a usage limit says so

Approach: Direct (Lane 0: bug fix with a diagnosis and failing tests)

## Diagnosis

Found in round 2 of the spike-log comparison (`experiments/`, local only). Since phase 74 a step
stopped by a provider's usage limit waits until the reset without spending an attempt
(`Scheduler.wait_for_limit`). It does that by parking the execution as `failed` with
`next_attempt_at` at the reset time, the same mechanics as a retry backoff. So the run's
derived status was `failed` for the whole wait (1 h 53 min in the experiment): the CLI and the
log said `running -> failed`, the web said "Retrying", and the journal only had the status line.

## Fix

The engine's mechanics are unchanged (the step is still `failed` with `next_attempt_at`, so the
claim query, `run --wait`, `count_active` and leases behave as before). On top:

- `wait_for_limit` records `detail.limit_until` and writes a `limit` journal line:
  "Waiting for the usage limit to reset. It carries on by itself at 11:31."
- `scheduler.limit_wait_until(execs)`: when every `failed` step of the run is backing off only for
  a usage limit (its `next_attempt_at` equals its `limit_until`, so a later ordinary failure
  doesn't count), the time it carries on. `refresh_run` then stores that sentence as the run's
  `error` (cleared when the run moves on); `is_limit_wait(run)` reads it.
- API: `limit_wait` on runs and executions. Web: shown status `limit-wait`, "Waiting for usage
  limit", neutral wait colour, and the run header shows the sentence. CLI: `runs list` and `runs
  show` print "waiting (usage limit)" and `note:` instead of `error:`.

## Tests

- `tests/core/test_engine.py`: a limit wait sets the run note and journal line; an ordinary retry
  isn't a limit wait; API and CLI output.
- `web/src/lib/runs.test.ts`, `words.test.ts`: shown status and word.
- Run list rows: a long run id is cut with an ellipsis instead of running under the status word.
