# Feature Specification: Rework Only What QA Sent Back

**Feature Branch**: `phase-74`

**Created**: 2026-12-17

**Status**: Approved for gap B only (user, 2026-12-17: "B"). Gap C (`each.<input>`, User Story 2, FR-004, FR-005's `each` part) and the Team template (User Story 3, FR-008) are deferred: not built.

**Input**: User: "Fix them" (the gaps found by the spike-log comparison of agentline against
Claude Code subagents, `experiments/spike-log/REPORT.md`). Gaps B and C of `docs/phase-74.md`.

## Context

A manager → developers → QA pipeline uses `for_each` twice: a build step and a QA step, one task
per item of the manager's plan, then a join and a router that loops back to the build when any
task needs changes. Two things go wrong:

- **B.** A loop back starts a new iteration of the build node, and a new iteration has no task
  records yet, so every task runs again, including the ones QA passed. The same happens to QA.
  That is wasted model calls, and it can break work that was already accepted.
- **C.** A QA task sees its own item from the plan, but not what its developer produced. The
  build node's output is one list for all tasks, and templates cannot pick "this task's entry".
  So a QA prompt can only be generic. In the experiment, Claude Code's manager wrote each QA
  reviewer a brief naming the developer's claims and the risks of that task; that brief is what
  caught a display bug agentline's generic QA missed.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A rework round redoes only the tasks QA sent back (Priority: P1)

A pipeline author adds `rerun: review.changes` to the build and QA nodes. When QA returns
CHANGES for tasks 11 and 14 out of five, the next round runs the developer and QA only for
those two; the other three keep their results from the round before.

**Acceptance Scenarios**:

1. **Given** five tasks of which QA sent back two, **When** the loop returns to build, **Then**
   build runs two tasks and the node's result list still has all five, in order.
2. **Given** the first iteration (no `review` yet), **Then** every task runs.
3. **Given** `review.changes` is present but empty, **Then** no task runs and all results are kept.
4. **Given** the plan changed an item between iterations, **Then** that item runs even if it is
   not listed (a changed item is new work).

### User Story 2 - A QA task can read its own developer's result (Priority: P1)

A QA prompt uses `{{each.build}}` (or `{{each.build.summary}}`): the entry of the build list at
this task's position. The manager's plan can also carry per-task checks (`{{item.qa_focus}}`).

**Acceptance Scenarios**:

1. **Given** a for_each QA node with `in: [plan, build]`, **When** task 2 renders `{{each.build}}`,
   **Then** it gets `build[2]`.
2. **Given** `each.<name>` where `<name>` is not a declared input, or the node has no `for_each`,
   **Then** validation reports it with the field position.

### User Story 3 - A ready-made "team" template (Priority: P2)

The template gallery has a **Team** template: a manager plans tasks with per-task QA checks,
developers build two at a time, QA reviews each task against its checks and its developer's
claims, and rework covers only what was sent back (at most 2 rounds). Needs Claude Code.

### Edge Cases

- `rerun` names tasks by the item's `id` field (compared as text) or by position (a number); a
  name that matches no task is ignored.
- A task that failed in the previous iteration has no kept result and runs again.
- A kept task is journalled ("task 3 kept from iteration 1") and is not a new attempt.
- `{{each.x}}` where `x` is not a list, or is shorter than the task index, renders as missing
  (optional blocks `{{#each.x?}}` skip).
- A large list input stored as an artifact reference is read from its file.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Agent and action nodes with `for_each` accept `rerun: <artifact>.<field>` (same
  syntax and input check as `for_each`).
- **FR-002**: On an iteration after the first, a task whose item equals the same position's item
  in the latest earlier iteration that finished it, and which is not named in `rerun`, keeps that
  result without running.
- **FR-003**: When the `rerun` value is missing, every task runs (today's behaviour).
- **FR-004**: In a `for_each` node's prompt and `with:` templates, `each.<input>` is the element of
  list input `<input>` at the task's index.
- **FR-005**: The validator checks `each.<input>` references and `rerun` paths.
- **FR-006**: Old pipelines behave exactly as before (both features are opt-in).
- **FR-007**: The editor shows `rerun` in the node's Advanced section with a plain explanation;
  the pipeline format docs and the Chat's node guide describe both.
- **FR-008**: A `team` template uses both and passes the template gallery's readiness and dry-run
  checks.

### Key Entities

- **Kept task**: a task record of the new iteration with status done, `attempts` 0 (no new
  attempt), journalled as "task N kept from iteration M".

## Success Criteria *(mandatory)*

- **SC-001**: In a test pipeline with 5 tasks and 2 sent back, the second round makes exactly 2
  build and 2 QA calls.
- **SC-002**: The spike-log experiment pipeline, rewritten to use `rerun` and `each`, validates and
  dry-runs clean.
- **SC-003**: All existing `for_each` and pipeline tests pass unchanged.

## Assumptions

- Matching by `id` then position covers how plans name tasks; no other key is needed.
- Kept results are not re-checked against the output schema (they passed it when produced).
- The QA depth itself (how thorough a reviewer is) stays a prompt matter; this spec gives the
  prompt the information to be specific.
