# Tasks: Rework Only What QA Sent Back, and QA That Sees Its Task

**Input**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Tests first (fail without the change)

- [ ] T001 [US1] `tests/pipeline/test_for_each.py`: build+QA loop, 5 tasks, 2 sent back: round 2
  makes 2 build and 2 QA calls; results keep all 5 in order (SC-001).
- [ ] T002 [US1] first iteration runs all; empty `rerun` keeps all; a changed item reruns.
- [ ] T003 [US2] `{{each.build}}` renders `build[idx]`; missing when not a list or too short.
- [ ] T004 [US2] validator: `each.x` not in `in:`, `each` without `for_each`, `rerun` without
  `for_each`, bad `rerun` path.

## Phase 2: Implementation

- [ ] T005 spec + validator fields (FR-001, FR-005).
- [ ] T006 `fan_out` keep logic + journal (FR-002, FR-003).
- [ ] T007 `each` context (FR-004).
- [ ] T008 editor Advanced field, docs, Chat node guide (FR-007).
- [ ] T009 [US3] `team` template + gallery test (FR-008).

## Phase 3: Verify

- [ ] T010 full suite, web tests, rewrite the experiment pipeline to use both and dry-run it (SC-002).
