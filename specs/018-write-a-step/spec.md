# Feature Specification: Write and Try a Step

**Feature Branch**: `feature/studio-next` (phase 86)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

The packaged templates keep each step's instructions in a file. The editor showed only that file's
path, so the most important text of a pipeline could not be read or changed in the app. Output
fields were raw JSON Schema, values had to be typed as `{{step.field}}`, and the only way to see
what a change does was a whole run.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Write the instructions (Priority: P1)

1. **Given** a step whose instructions are in a file, **When** I choose it, **Then** I see and edit
   the text, and Save writes the pipeline and the file together.
2. **Given** the file changed outside the app since I opened it, **When** I save, **Then** nothing
   is overwritten and I'm told.
3. **When** I pick a value, **Then** it lands at the cursor and the step reads that output.

### User Story 2 - Try it (Priority: P1)

1. **Given** earlier runs, **When** I open Try this step, **Then** its inputs are filled in from the
   newest run that has them, also for a step added since.
2. **When** I press Try it, **Then** the step runs once with my unsaved text, and I see the answer,
   its time and cost, and whether it filled in the output fields.
3. **Given** a step that needs a repository, **Then** I'm told it needs a run.

### User Story 3 - Name the output fields (Priority: P2)

1. A simple schema shows as a list; one that says more than the list can stays JSON.

### Edge Cases

- `..`, absolute paths, hidden files and links leading out of the pipeline's folder are refused.
- A run whose old results are gone just isn't offered.

## Requirements *(mandatory)*

- **FR-001**: Only text files inside the pipeline's own folder can be read or written this way.
- **FR-002**: A try records no run, writes nothing to the pipeline and runs no other step.
- **FR-003**: A try is a recorded job with its cost, outside the background AI's daily budget.
- **FR-004**: Values and answers are redacted like run data.
- **FR-005**: Pipeline history covers the files, and restoring a version restores them.
