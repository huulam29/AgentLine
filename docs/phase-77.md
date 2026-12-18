# Phase 77: a run's status is current when a step starts

Approach: Direct (Lane 0: bug fix with a diagnosis and a failing test)

## Diagnosis

Seen in the shortlist run on spike-log (`experiments/`, local only): the run showed `pending`
("Not started") for the 5 minutes the manager step worked, and `waiting (usage limit)` after the
limit reset while QA was already running again. `Scheduler.claim` moves an execution to
`running` (`claim_next`) and journals it, but never called `refresh_run`; every other status
change does. So the run's derived status stayed at its previous value until the step finished.

## Fix

`Scheduler.claim` calls `refresh_run` after the claim. A run already `running` costs one read of
its executions and no write.

## Test

`tests/core/test_engine.py::test_a_run_shows_running_as_soon_as_a_step_starts`: the run reads
`running` from inside its first step, and again inside the step after a usage-limit wait.
