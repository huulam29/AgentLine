# Phase 132: get results out

Approach: Spec Kit (specs/037-results-out), Lane 1.

- **Save as table** (Runs, Select): `runtable.py`, `POST /api/runs/table`. Runs whose results have one table under the
  same name are joined row by row; other results are one row each.
- **New email** (Save, under a result): `newEmail` in `lib/exports.ts`, a `mailto:` link, so the person's own mail app
  opens and nothing is sent by Agentline. Over 1,900 characters the text is copied instead, since Windows cuts longer
  links.
- The columns of this file and of a list's file follow the step's `output_schema` (`runtitles.shown_result`): the store
  keeps fields in alphabetical order, which put the amount before the date.

Not tried: a real mail app, and opening the file in Excel.
