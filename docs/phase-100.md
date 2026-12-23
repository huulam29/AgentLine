# Phase 100: delete a run for good

Approach: Spec Kit (specs/029-delete-runs, written by hand). Lane 2.

- **Ledger migration 5**: `runs.deleted_at`. The row of a deleted run stays as a stub without its input.
  `get_run`, `list_runs`, `run_row`, `search_runs` leave it out, so every caller sees "no such run".
  `get_run_by_dedupe` finds it (nothing starts again), numbers count it, and so do costs
  (`list_runs(deleted=True)`).
- **`ledger/forget.py`** (both backends): one transaction removes executions, results, links, tasks, effects,
  journal, messages, events, name and search text, empties jobs and the list row, and keeps only ids in the
  audit rows. A result another run has too stays.
- **`runforget.py`**: only ended runs; the records kept as files (Problem, analysis, review, crash reports that
  name the run), then the ledger, then the files of outputs. Any output can also be a file: one kept in the
  ledger is written out when a step gets it by reference. Their hashes wait on the stub until the files are
  gone; `serve` finishes that at start (`runforget.finish`).
- SQLite zeroes what it frees (`secure_delete`) and the write-ahead log is emptied afterwards. That is no
  promise about the disk or earlier copies of rows.
- **`tests/test_runforget.py`** plants a word in every place a run can hold text and looks for it in every
  table and file. Add a place there when a run gets a new one.
- API `POST /api/runs/delete`, Chat `run_delete`. No CLI command.
- Tests: don't call `monkeypatch.undo()`: it also ends the temporary `AGENTLINE_HOME`.
