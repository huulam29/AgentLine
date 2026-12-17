# Implementation Plan: Rework Only What QA Sent Back, and QA That Sees Its Task

**Branch**: `phase-74` | **Date**: 2026-12-17 | **Spec**: [spec.md](spec.md)

## Summary

**Scope (2026-12-17):** gap B only, as the user approved. Design steps 3 and 5 (`each`, Team template) are deferred.

Two opt-in additions to `for_each`, both inside `pipeline/` (no ledger schema, scheduler or API
change): `rerun:` lets `fan_out` keep earlier iterations' task results, and an `each` template
namespace gives a task its own entry of a list input. Then a `team` template that uses them.

## Technical Context

Python 3.11+, stdlib. Tests: pytest with `FunctionRunner` fakes (`tests/pipeline/test_for_each.py`),
validator tests, template gallery tests. Web: one Advanced field in the node inspector (vitest).

## Constitution Check

- Durability: kept results are read from the ledger's own task records of the same run, inside
  the execution's handler; they are written as new task rows of this execution in one tx, so a
  crash replays them. No transition changes. Pass.
- Secrets: kept results are already redacted task records. Pass.
- Testing: fakes only; SC-001 fails without the change. Pass.
- Pipeline format: fields are added, none renamed or removed; old pipelines unchanged. Pass.

## Design

1. `pipeline/spec.py`: `rerun: str | None` on agent/action (allowed field lists); validator reuses
   the `for_each` path check, requires `for_each`, and checks `each.<input>` references against
   `in:` (`template.references`).
2. `pipeline/compile.py` `fan_out`: before running, if `n.rerun` and `ex.iteration > 1`, load the
   run's task records for this node from earlier iterations (`tx.list_tasks(run_id)`), take per
   index the latest done record, and keep it when its item equals the current item and the task is
   not named by the `rerun` value. A missing `rerun` value keeps nothing. Kept tasks are written as
   done records with `detail.kept_from` and journalled.
3. `fan_out` task context: `each` = `{name: value[idx]}` for every list-valued input (artifact
   references read via `ArtifactRef`).
4. Editor: `rerun` in Advanced (`web/src/lib/fieldWords.ts`, inspector), docs
   (`docs/pipeline-format` section on `for_each`), Chat node guide line.
5. `templates/team/`: pipeline, manager/dev/qa prompts, schemas, `gather.py`; gallery metadata.

## Files

`src/agentline/pipeline/{spec,validate,compile,template}.py`, `ledger/base.py` (TaskRecord detail
if absent), `templates/team/*`, `web/src/lib/fieldWords.ts`, inspector field, docs, tests.

## Risks

- A plan that renumbers tasks between iterations: matching by `id` first avoids keeping the wrong
  result; equal-item check is the second guard.
- Bigger prompts with `{{each.build}}` on large outputs: the same artifact-reference rendering as
  other inputs applies.
