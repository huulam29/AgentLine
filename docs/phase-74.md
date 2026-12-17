# Phase 74: gaps found by the spike-log comparison

Approach: Direct (Lane 0 bug fixes A and D); Spec Kit for B (Lane 1, `specs/012-team-rework`, approved for B only; C deferred)

The experiment in `experiments/spike-log/` (not in git) ran 5 real spike-log tasks with agentline
and with Claude Code subagents. It found these gaps in agentline:

| | Gap | Lane | Status |
|---|---|---|---|
| A | A usage limit ("You've hit your session limit · resets 12:30am") used up a node's attempts within seconds; the run went dead and needed a manual retry | 0 (bug) | fixed here |
| B | A rework loop re-runs every `for_each` task, not only the ones QA sent back | 1 | fixed here (spec 012) |
| C | A `for_each` QA step can't see its own task's developer result, so its prompt can't carry task-specific checks (Claude Code's manager wrote one per task, and that caught a bug agentline's QA missed) | 1 | deferred (spec 012, not approved yet) |
| D | The run review never saw the burned attempts: it counted only node attempts, not a `for_each` task's own | 0 (bug) | fixed here |

The run review, failure triage and the effect advisor were off during the experiment
(`AGENTLINE_REVIEW/TRIAGE/ADVISOR=off`, and the runs used `agentline run --wait` / `worker`, not
`serve`). Computing the run's review signals afterwards (no model call) gave only "retried by
hand 1 time": with D unfixed, a review would not have noticed A, and nothing in the signals
covers B or C (every task passed; there was no rework).

## A. Usage limits wait instead of failing

- `errors.RateLimited(message, resume_at)`: the engine-level signal. `runners.common.UsageLimited`
  is a `RunnerError` (cost and transcript kept) and a `RateLimited`.
- `runners.common.usage_limit_resume(text, now)`: Claude Code's "hit your session/weekly limit ·
  resets 12:30am (America/Chicago)" (time zone honoured, next occurrence), the older
  "usage limit reached|<epoch>", or a rate-limit message with no time (wait 15 min).
- The claude-code runner raises `UsageLimited` for an `is_error` result or a non-JSON exit whose
  text is a usage limit.
- `Scheduler.wait_for_limit`: the execution goes back to failed-and-waiting with
  `next_attempt_at` = reset + 60 s, **the same attempt**, `detail.limit_waits` + 1, and an error
  that says "waiting until <time>, attempt not used". After `MAX_LIMIT_WAITS` (12) waits, or a
  reset more than 8 days away, it is an ordinary retryable failure.
- `for_each`: when every failed task hit a usage limit, the node raises `RateLimited` with the
  latest reset; finished tasks keep their results. A real failure alongside a limit spends an
  attempt as before.

## B. `rerun:` on a for_each node

```yaml
build:
  for_each: plan.tasks
  rerun: review.changes   # on a loop back, only these items run again
  in: [plan, review?]
```

- `NodeSpec.rerun` (agent and action nodes). Validation: it needs `for_each`, and its first part
  must be a declared input (usually the optional `review?`).
- `compile._kept`: on an iteration after the first, when the `rerun` value exists, each task
  whose item equals the item an earlier iteration of this node finished at the same position,
  and which the value doesn't name, keeps that result. Text entries (a dict's keys or a list's
  strings) name an item's `id`; numbers name a position. No value (first round, or the input is
  absent): everything runs, as before.
- A kept task is a new done task record of this execution with `attempts` 0, journalled "task N
  kept from iteration M". Results stay in item order, so the join step sees every task.
- Editor: Advanced field "On rework, redo only"; the Chat's node guide mentions it.
- Without `rerun`, nothing changes.

## D. Review signals see task retries

`review.signals` adds each `for_each` task with more than one attempt (`{"node", "iteration",
"attempts", "task"}`; a manual retry of the node does not reset them) and `limit_waits`;
`signal_lines` says "work task 1 (iteration 1) took 2 attempts" and "waited N time(s) for a usage
limit to reset". Both count towards the run's trouble score.

## Tests

`tests/pipeline/test_rerun.py`: a build + QA loop with 5 tasks where 2 are sent back makes
exactly 2 build and 2 QA calls in round 2; an empty value keeps all; positions; no `rerun` reruns
everything; validation.


`tests/runners/test_usage_limit.py` (parsing), `test_claude_code.py` (a `mode:limit` fake
claude), `tests/core/test_engine.py` (waits keep the attempt; the cap; a reset too far away),
`tests/pipeline/test_for_each.py` (limited tasks rerun alone, review signals; a real failure next
to a limit spends an attempt).
