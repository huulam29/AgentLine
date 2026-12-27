# Phase 134: real Excel files

Approach: Spec Kit (specs/039-excel-files), Lane 1.

Tables were saved as CSV with commas. Excel splits a CSV at the character that the computer's language uses, a semicolon
in much of Europe, so whole rows landed in one cell. `xlsxwrite.py` (standard library) writes .xlsx instead: from the Save
menu (one file, a sheet per table), from several runs, from a list, and from `file.save` with a name ending in .xlsx.

- A text becomes a number or a date only when it can't be read two ways: `78.00` and `2026-03-10` do, `007`, `+49 ...`,
  `1,234` and 16 or more digits stay text. A text is never a formula, so no apostrophe is put in front of it.
- The same table gives the same bytes. A `file.save` that crashed after writing finds its file by comparing them.
- `if_exists: append` is refused for .xlsx.
- `GET /api/lists/{id}/csv` stays.

Checked with our own reader, openpyxl and the preview of macOS. Not opened in Excel itself.

The store sorts the fields of a result. A value that an action takes whole (`{{step}}`, `{{step.rows}}`) now has them in
the order of the `output_schema` of its step (`plainvalue.in_order`), so the columns of a saved .csv or .xlsx do too.
