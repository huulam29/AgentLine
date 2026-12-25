# Feature Specification: A File in the Email

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

Every Monday the pipeline makes a table. I want it in my mail as an Excel file, not as text I have to copy.

## Requirements

- **FR-001**: **Send an email** can attach a step's result as a file. Its name's ending picks the kind, as in **Save a
  file**: .xlsx, .csv, .md, .txt, .json, .html. Without a name, a result with a table is an Excel file and any other a
  text file.
- **FR-002**: Only a result can be attached, never a file by its path: a pipeline that someone shares must not be able to
  send files from the computer.
- **FR-003**: A file over 10 MB stops the step before anything is sent, and says so.
- **FR-004**: Emails without a file are the same as before.
