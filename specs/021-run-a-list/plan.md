# Implementation Plan: Run a List

**Branch**: `phase-89-batch-runs` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Constitution check

- Durability: the row, its run, its audit row commit in one transaction. The loop holds no state. Pass.
- People decide: no bulk approve; gates are untouched. Pass.
- Secrets: cells, answers and titles are redacted before they are written; file names stay out of
  URLs; audit rows have no input. Pass.
- One engine: a list only submits and retries runs through the scheduler. No new path in the
  worker. Stdlib only. Pass.
- Tested: fakes only; a restart in the middle, double starts, limits, hostile files. Pass.

## Design

1. **Ledger** (`ledger/batches.py`, one mixin for both backends like `runinfo.py`): `batches` and
   `batch_rows`. Shared answers are stored once per list, a row stores only its own. A row is
   `queued`, `started` or `left-out`. "Retry" puts a row with a run back to `queued`, so retries
   obey the same limit.
2. **Reading** (`textfiles.read_table`, `tables.py`): files and pasted text to rows; header guess,
   matching, conversion per kind of question, problems in sentences.
3. **Engine** (`lists.py`): `preview`, `start`, `pause`, `resume`, `stop`, `retry_failed`,
   `ListRunner` (loop in `serve`), page data, CSV.
4. **API** (`api/lists.py`), **CLI** (`agentline lists`), **Chat** (`run_list`, `list`).
5. **Web**: `lib/lists.ts`, `components/RunAList.tsx` (in Start a run), `ListsPage.tsx`,
   `ListStrip.tsx` (on a run of a list), `styles/lists.css`.
6. **Not drowning**: `search_runs(in_list=...)`, a `list` on run rows and approvals.

## Risks

- A list of many failing runs burns money: it pauses after five failures in a row.
- Approving many runs at once lets them go on together; the worker's own limit still holds.
