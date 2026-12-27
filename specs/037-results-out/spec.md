# Feature Specification: Get Results Out (one table from several runs, and email)

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I read the receipts of each week in a run of their own. At the end of the quarter I want one spreadsheet. And when a
result is meant for somebody, I want it in an email that I can still read before it goes out.

## Requirements

- **FR-001**: In Runs, after Select, "Save as table" makes one spreadsheet file (.csv) of the ticked runs, oldest first.
- **FR-002**: When every ticked run's result has one table under the same name, the file has all of their rows, with
  the run and its date in front. Otherwise it has one row per run and one column per field of the results.
- **FR-003**: The pipeline is a column of its own when the runs are of more than one.
- **FR-004**: Runs without a finished result are left out, and the page says how many. When none has one, it says so and
  makes no file.
- **FR-005**: At most 500 runs. Text that a spreadsheet would run as a formula is made harmless, as in every export.
- **FR-006**: "Save" of a result has "New email": the person's own mail app opens with the subject and the text filled
  in. Agentline sends nothing.
- **FR-007**: A text too long for that is copied, and the email says to paste it.

## Decided here, open to the reviewer

- *The mail app, not the email connection*: it needs no setup, and a person reads it before it goes out. Sending from a
  pipeline already exists (`email.send`).
- *Other texts of a result are not in the file when tables are joined*: a total per run makes no sense beside each row.

## Out of scope

Excel files (.xlsx); adding up columns.
