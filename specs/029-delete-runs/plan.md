# Implementation Plan: Delete a Run for Good

**Branch**: `phase-100-delete-runs` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Lane 2**: ledger schema change (migration 5: `runs.deleted_at`), override 4.

- The `runs` row stays, emptied (`deleted_at` set). `get_run`, `list_runs`, `run_row`, `search_runs` leave it
  out, so every caller sees "no such run"; `get_run_by_dedupe`, run numbers and `list_runs(deleted=True)`
  (costs) still count it.
- `ledger/forget.py`: one mixin for both ledgers, `forget_run` in one transaction.
- Large outputs are files. Their hashes are kept on the row until the files are gone; removing them holds the
  write lock and checks again that no run uses the same content. `serve` finishes leftovers at start.
- `runforget.py`: checks, the JSON records (issue, triage, review, probes), the ledger, then the files.

**Constitution check**: II, the audit row of the deletion commits with it, and earlier rows stay; III n/a.
The main test plants a marker in every place a run can hold text and looks for it everywhere afterwards.
