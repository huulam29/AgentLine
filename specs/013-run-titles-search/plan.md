# Implementation Plan: Find, Name and Tidy Up Runs

**Branch**: `phase-81-run-titles` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Summary

A side table `run_info` (ledger migration 3) holds what people set (name, pin, archive) and what is
derived (automatic title, search text). A small loop in `serve` fills the derived part. New slim
endpoints feed the list, the home page and approvals.

## Constitution Check

- Durability: no transition, lease or effect changes; `runs` rows are never written. Pass.
- Secrets: text is redacted with `app.redactor` before it is cut, folded and stored. Pass.
- Stdlib only: plain substring search, no FTS extension (Postgres parity, no new dependency). Pass.
- Tests: contract suite, unit, API, vitest; fakes only. Pass.

## Design

1. **Table** `run_info(run_id PK, title, title_search, auto_title, pinned_at, archived_at, source_at,
   search)`, indexes on `runs (created_at, id)`, `(flow, created_at, id)`, `(updated_at)`. A side
   table because `runs` rows become `Run(**row)` and any write there risks `updated_at`.
2. **Shared SQL** `ledger/runinfo.py`: one mixin used by both ledgers (`?` and `instr` are
   translated for Postgres), so the two can't drift.
3. **Archived** means `archived_at >= runs.updated_at` and the run has ended: new activity brings a
   run back without the scheduler knowing about archiving.
4. **Titles** `runtitles.py`: pure title/search-text functions, `RunIndex.step()` (at most 50 runs per
   write transaction, newest first) and its loop; edits (`edit_run`, `archive_runs`).
   Runs waiting for a person are indexed too, so an approval card has the result's title.
5. **API**: `GET /runs/search`, `GET /runs/latest`, `PATCH /runs/{id}`, `POST /runs/archive`; titles
   added to `GET /runs/{id}`, `/approvals`, `/approvals/history`. `GET /runs` is unchanged.
6. **Web**: `lib/runList.ts` (rows, day groups, merge, selection), `components/RunList.tsx`,
   `styles/runs.css`; `lib/runNames.ts` goes away.
7. **Chat**: actions `run_edit` and `find_runs`; titles in LIVE STATE; a `find_runs` lookup.
   **CLI**: `runs list --search`, `runs rename|archive|unarchive`.

## Risks

- Substring search reads every row's text: bounded by capping it at 6,000 characters a run.
- Older code refuses the migrated database (the usual backup is written first).
