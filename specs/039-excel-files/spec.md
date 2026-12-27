# Feature Specification: Real Excel Files

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I save the table and open it in Excel, and every row is in one cell. My Excel expects semicolons between the columns,
because my computer is German.

## Requirements

- **FR-001**: Tables are saved as an Excel file (.xlsx): from a result, from several runs, and from a list. It opens in
  Excel, Numbers and Google Sheets with its columns apart, in every language.
- **FR-002**: Numbers and dates (2026-03-10) are numbers and dates, so they can be added up and sorted. What only looks
  like a number stays text: a leading zero, a plus sign, a thousands separator, more than 15 digits.
- **FR-003**: Text never becomes a formula.
- **FR-004**: The first row is bold and stays in place. Columns are as wide as they need, up to a limit.
- **FR-005**: A result with several tables is one file with a sheet for each.
- **FR-006**: `GET /api/lists/{id}/csv` stays for scripts.

## Decided here, open to the reviewer

- *.xlsx instead of .csv in the menus, not next to it*: two entries for the same table would make people choose without
  a reason to.
- *Written with the standard library*, like the Word file: no new dependency.
