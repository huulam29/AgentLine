# Implementation Plan

- `runtable.py` `spreadsheet(app, ids)`; `POST /api/runs/table {runs}` -> `{name, csv, left_out}`. Shares `_cell` and
  the column words with `lists.spreadsheet`.
- Web: a button in the Runs selection bar; `mailto()` in `lib/exports.ts`, an entry in `SaveMenu.tsx`.

No Chat action: both hand a file or a draft to the person, like the other downloads (docs/phase-25.md).
