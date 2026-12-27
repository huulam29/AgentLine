# Feature Specification: Go On From a Run

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

Every Friday I write the weekly update. I open last week's run, see what I typed then, and type most of it again. Or a
run turned my notes into a summary, and I want the reply drafter to work on that summary: copy, close, find the
pipeline, start, paste.

## Requirements

- **FR-001**: Every run has "Run again" (its menu; a button once it ended). It opens Start a run with that run's
  answers, to change or start as they are.
- **FR-002**: Nothing starts by itself. Cancel leaves the person on the run they came from.
- **FR-003**: What "Ask for changes" added to a run's input isn't carried over: running again is a fresh start.
- **FR-004**: A question the pipeline got since then shows its own default.
- **FR-005**: A finished run has "Use in another pipeline": the person picks the pipeline and the result is in the box
  that takes the most text. A line says which box.
- **FR-006**: "Start empty" takes the filled-in answers out again.
- **FR-007**: A result that isn't shown whole (over 1 MiB) is refused, not cut.
- **FR-008**: The answers and results stay in the page's memory, never in the browser's storage.

## Decided here, open to the reviewer

- *A person moves the result on, not the engine*: chaining pipelines automatically needs a trigger, budgets and loop
  protection. This covers the everyday case with none of that.
- *Runs keep no link to each other*: the new run is an ordinary one.

## Out of scope

Starting one pipeline when another finishes; handing a result to a list of runs.
