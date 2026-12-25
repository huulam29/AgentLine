# Implementation Plan

- `xlsxwrite.py`; `POST /api/files/xlsx {sheets: [{title, rows}]}`; `GET /api/lists/{id}/xlsx`.
- `POST /api/runs/table` (new in spec 037, not released) gives `rows` instead of `csv`.
- Web: `saveChoices` has one Excel entry; the runs list and the list's page save .xlsx.
