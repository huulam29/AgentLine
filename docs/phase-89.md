# Phase 89: run a list

Approach: Spec Kit (specs/021-run-a-list, written by hand). Lane 2.

- **Ledger** migration 4: `batches` and `batch_rows` (`ledger/batches.py`, both backends). A row's run
  is created in the transaction that marks the row started, with the dedupe key `list:<list>:<row>`, so
  a kill at any point leaves a row with one run or none.
- **`lists.py`**: checks, `ListRunner` (a loop in `serve`, no state of its own), pause / resume / stop /
  retry, the views and the CSV. A list pauses itself for the month's budget, a setup problem, or five
  failures in a row. Runs that wait for a person take no place; usage-limit waits do.
- **`tables.py`** (stdlib, bounded): Excel, CSV and pasted text to rows; columns matched to questions by
  name; cells converted to answers; the CSV can't start a formula in a spreadsheet program.
- **API**: `/api/lists` (`api/lists.py`). `GET /runs/search?lists=apart` leaves list runs out; approvals
  and runs carry `list: {id, title, row}`.
- **One entry per list** in Runs, Today, Approvals, the badge, notifications (browser and Mac) and chat
  apps. Web: `lib/lists.ts`, `RunAList.tsx`, `ListsPage.tsx`.
- **Chat**: `run_list`, `list`. **CLI**: `agentline lists [start|pause|resume|stop|retry]`.

## Not done / limits

- There is no "approve all": each answer is decided on its own.
- 200 rows is fixed. The estimate needs three finished runs of the pipeline.
- `agentline lists start` needs `serve` (or `worker`) running for its runs to start.
- Postgres code is written, but its tests skip without a server, as before.
- Seen with the demo's stand-in AI, not a real model.
