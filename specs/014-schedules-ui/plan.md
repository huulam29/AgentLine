# Implementation Plan: Run on a Schedule

**Branch**: `phase-82-schedules` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

Lane 2 (Q1 boundary, Q3 duration, Q4 triggers, Q5 size: 4/5).

## Constitution Check

- Durability: dedupe keys and the submit path are unchanged. The new "since" floor only removes
  fire times. Pass.
- Secrets: credentials refused in `trigger.input`, message without the value. Pass.
- Format: two added fields, none renamed. Pass. Engine core: stdlib only. Pass.
- Audit: set, pause, resume, turn off write audit rows. Pass.

## Design

1. `pipeline/spec.py`, `validate.py`: `trigger.input`, `trigger.enabled`; `redact.credential_in`.
2. `schedules.py`: paused schedules are skipped; input merged; `ScheduleState`
   (`<home>/state/schedules.json`: `{pipeline: {key, active, since}}`). `note()` sets `since` when a
   schedule appears, changes timing or is resumed. The loop notes what it sees at start and after
   each reload, the API notes at the moment of the click; the catch-up walk stops at `since`. With
   no state file (upgrade) nothing has a `since`, so behaviour is as before.
3. `schedule_words.py`: cron -> sentence (12/24 h), notes, and the simple choice it equals, if any.
   The server is the only place that puts a cron into words; the browser only turns a choice into cron.
4. `api/schedules.py`; `history.record` + `app.audit` + `ScheduleState.note`.
5. Web: `lib/schedules.ts` (choice -> cron, dates), `ScheduleDialog.tsx`, `ScheduledPage.tsx`,
   `styles/schedules.css`; card line, editor "Starts" row, palette, More menu.
6. Chat: `schedule` action (`op`: set | pause | resume | clear), LIVE STATE lists schedules.

## Alternatives rejected

- `since` in the pipeline file: survives everything, but puts engine bookkeeping in a file people
  read, and hand edits wouldn't set it.
- A ledger table: a migration for a few bytes of local state.
