# Feature Specification: Ask for Changes Keeps the Earlier Steps

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24 ("you don't wait for my input"); for review

A pipeline reads a page, pulls out the facts, then writes a post. I ask for "shorter". Today all three steps run again: I
wait and pay for the first two, and the facts can come out different under a text I had nearly accepted.

## User stories

1. **P1.** I ask for changes on a finished run or at an approval. The steps before the one that writes the result keep what
   they had, cost nothing, and the new run says so.
2. **P1.** I want fresh numbers too: a tick next to the box does everything again.

## Requirements

- **FR-001**: Ask for changes keeps the result of each step before the ones that wrote the result, when it is safe to.
  Kept: AI steps, routers, and actions that only read (`web.read`).
- **FR-002**: Never kept: approvals, waits and chats (a person decided about that run), actions that save, send or run
  something, steps that work per item, steps with a workspace, and steps that ran more than once.
- **FR-003**: A step that reads the person's words or the last result runs again, and so does everything after it.
- **FR-004**: Nothing is kept once the pipeline changed since the earlier run started: its steps, or its instruction files.
- **FR-005**: Creating the new run and completing its kept steps is one transaction. A crash leaves no run or the whole of
  it. Each kept step goes through the ordinary completion: journal, lineage, routing, tokens.
- **FR-006**: If the earlier run or its result is gone by then, the step simply runs.
- **FR-007**: The person sees which steps are kept before asking, and on the new run's steps afterwards.
- **FR-008**: `fresh: true` (API, Chat, the tick) keeps nothing. Try again on a rejected run is as before: everything runs.
- **FR-009**: Runs with kept steps don't count in what a run usually takes.

## Clarifications (decided here, open to the reviewer)

- *Why not keep an approval before the kept steps?* It would let a run pass an approval nobody gave it.
- *Per-item steps?* They would save the most, but their tasks are separate records that later loops read. Left for later.
- *Is keeping the right default?* Yes: the words are given to the step that wrote the result, so repeating the steps before
  it can only change what nobody asked to change.

## Edge cases

A pipeline without earlier steps (as before); a branch that was skipped (the router's choice is kept, so it is skipped again);
a kept result corrected by a person at an approval (the corrected one is kept); an older run deleted later (the new run
has its own link to the output, which stays).
