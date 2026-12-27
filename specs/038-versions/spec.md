# Feature Specification: Versions of a Result

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I asked for changes three times. That made four runs with nearly the same name, and the second one was the best. I want
to go back and forth between them.

## Requirements

- **FR-001**: The page of a run that was made by Ask for changes or Try again, and of every run it came from, lists the
  versions in the order they were made: "Version 1", "Version 2". The one on the page is marked.
- **FR-002**: Each version says what was asked for, and opens with one click.
- **FR-003**: "Compare with version N" opens this version next to the one that it came from.
- **FR-004**: A run without other versions shows nothing.
- **FR-005**: Deleted runs aren't listed; the others are numbered without a gap.
- **FR-006**: Versions are found among the pipeline's last 100 runs.

## Decided here, open to the reviewer

- *Worked out from the runs' inputs*, like "Compare with the earlier try" (phase 90), and not a new table: it also works
  for the runs that exist already.
- *The Runs list stays flat*: folding versions there would hide a run that waits for an answer.
