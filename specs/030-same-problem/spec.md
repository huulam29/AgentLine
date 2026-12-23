# Feature Specification: The Same Problem, Once

**Feature Branch**: `phase-108-more`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

A pipeline that runs every hour breaks on Friday. On Monday, Problems shows sixty rows that say the same thing,
the badge says 60, and closing them takes sixty clicks.

## User story

I open Problems and see one row: "Import orders failed at step Read file, 60 times". I fix the pipeline, set it to
Fixed, and the row is gone. If it fails again, it comes back.

## Requirements

- **FR-001**: Problems with the same title and the same plain summary, both still open or both closed, are one row. It
  shows how many there are and when it last happened.
- **FR-002**: The status set on a row applies to all of them; a note without a status goes to the latest one.
- **FR-003**: Every run behind a row can be opened from it.
- **FR-004**: Counts (tabs, badges, Today) count rows, since that is how many things there are to fix.
- **FR-005**: Closing covers the ones that exist at that moment. A later failure opens a new row.
- **FR-006**: The Chat can do it: the `issue` action takes `same: true`, and it sees rows, not repeats.
- **FR-007**: Pipelines has a search box once there are more than nine.

## Decided here, open to the reviewer

- *Grouping by title and summary, not by error text*: raw errors differ by path or time and would split one cause.
- *"Won't fix" doesn't silence later failures*: hiding a new failure is worse than one more click.

## Out of scope

Pausing a schedule that keeps failing; grouping in `agentline issues list` and in App reports.
