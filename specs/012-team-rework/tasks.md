# Tasks: Rework Only What QA Sent Back, and QA That Sees Its Task

**Input**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Tests first (fail without the change)

- [x] T001 [US1] `tests/pipeline/test_for_each.py`: build+QA loop, 5 tasks, 2 sent back: round 2
  makes 2 build and 2 QA calls; results keep all 5 in order (SC-001).
- [x] T002 [US1] first iteration runs all; empty `rerun` keeps all; a changed item reruns.
- [ ] ~~T003~~ (deferred) [US2] `{{each.build}}` renders `build[idx]`; missing when not a list or too short.
- [x] T004 [US2] validator: `each.x` not in `in:`, `each` without `for_each`, `rerun` without
  `for_each`, bad `rerun` path.

## Phase 2: Implementation

- [x] T005 spec + validator fields (FR-001, FR-005).
- [x] T006 `fan_out` keep logic + journal (FR-002, FR-003).
- [ ] ~~T007~~ (deferred) `each` context (FR-004).
- [x] T008 editor Advanced field, docs, Chat node guide (FR-007).
- [ ] ~~T009~~ (deferred) [US3] `team` template + gallery test (FR-008).

## Phase 3: Verify

- [x] T010 full suite (1346 passed), web tests (351), the experiment pipeline with `rerun` validates (SC-002; `each` deferred).
