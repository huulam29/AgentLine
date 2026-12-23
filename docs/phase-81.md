# Phase 81: find, name and tidy up runs

Approach: Spec Kit (specs/013-run-titles-search). Lane 2: the ledger schema and the HTTP API change.

## What changed

- **Run titles** (`runtitles.py`): a person's name for the run, else a title-like field of the
  result (title, subject, headline, name...), else the input's ticket key / title field or first
  line. Shown in the run list, the run header, Approvals (cards and recent decisions) and the
  Pipelines cards.
- **Ledger migration 3**: a side table `run_info` (title, pin, archive, automatic title, search
  text) plus indexes on `runs`, for SQLite and Postgres (`ledger/runinfo.py` has the shared SQL).
- **`RunIndex`**, a small loop in `serve`, fills titles and search text: at most 50 runs per
  step, only for runs that changed.
- **API**: `GET /api/runs/search`, `GET /api/runs/latest`, `PATCH /api/runs/{id}`,
  `POST /api/runs/archive`; `title` and `number` on `/api/runs/{id}` and both approvals lists.
  `GET /api/runs` is unchanged.
- **Web**: `components/RunList.tsx`, `RunRename.tsx`, `lib/runList.ts`, `styles/runs.css`.
  `lib/runNames.ts` (which loaded every run to number them) is gone.
- **Chat**: actions `run_edit` and `find_runs`, and a `find_runs` lookup for the built-in harness.
- **CLI**: `agentline runs list --search/--archived`, `runs rename|archive|unarchive`.

## Decisions

- People's edits never write the `runs` row, so `updated_at` doesn't move (Problems reads that as
  "happened again") and no state transition is involved. They are audited with who did it.
- Archived means `archived_at >= runs.updated_at` and the run has ended: retrying an archived run
  brings it back by itself.
- A run that is going or waiting can't be archived; the answer says why.
- Titles and search text are redacted first and cut second, so half a secret can't be stored.
- Search ignores case and accents; every word must match; `#23` finds run number 23.
- Run numbers are computed in the database, so they are right on every page.
- A row's second line shows the time of day under an earlier day's heading, not "yesterday" again.
- The filter stays while you open runs, and isn't remembered after a reload.
- On a phone the list opens to pick a run and folds once one is open.
- The list skips its 5 s refresh while the tab is hidden.

## Measured

A seeded database with 5,000 runs, in-process requests, median of 12:

| Request | Before | After |
| --- | --- | --- |
| Run list | `/runs?limit=500`: 89.5 ms, 986 KiB | `/runs/search`: 6.6 ms, 16 KiB |
| Pipelines page, every 5 s | the same 89.5 ms, 986 KiB | `/runs/latest`: 3.1 ms, 1 KiB |
| Approvals | 4.7 ms, plus the full run list | 3.5 ms, 10 KiB |
| Search, common words | not possible | 7.3 ms |
| Search, one match / no match | not possible | 32 ms / 37 ms |

Opening an old database: migration and backup 119 ms, first list with no titles filled yet 5.0 ms.
Filling all 5,000 runs took 2.0 s in 101 steps (median 19 ms, longest 28 ms). An idle step costs
0.03 ms of CPU every 2 s. The database grew from 37.6 MB to 61.4 MB.

## Not done / limits

- The Postgres SQL has contract tests, but they were skipped: no server here.
- Until an old run is filled it shows as "Summarize and approve #23", and a search can miss it (the list
  says that older runs are still being read).
- A title can change from the input's to the result's shortly after a run finishes.
- Search covers the first 2,500 characters of the input and 3,500 of the result; a result over
  256 KiB is searched by its summary.
- Runs from before 1.0 that recorded a rejection as a failure appear under the Failed filter, with
  the word Rejected.
- The chat apps' `/runs` answer still lists runs without titles.
- The Chat actions were tested with fakes, not a real model.
