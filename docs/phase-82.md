# Phase 82: run a pipeline on a schedule, without writing cron

Approach: Spec Kit (`specs/014-schedules-ui`), Lane 2, written by hand and built under the user's
blanket permission of 2026-12-23; for review.

## What changed

| Area | Files | Notes |
|---|---|---|
| Pipeline format | `pipeline/spec.py` | `trigger.input` (a mapping) and `trigger.enabled: false`, for schedule triggers only. Old files are unchanged. |
| Engine | `schedules.py` | Paused schedules are skipped; `input` is merged into the payload; `ScheduleState`. |
| Words | `schedule_words.py` | The only place that turns cron into a sentence, and into the form's simple choice. |
| API | `api/schedules.py` | List, one, preview, set, pause, resume, turn off. Through `apply_model`, history and an audit row (`schedule.set`, `.pause`, `.resume`, `.off`; never the input). |
| Secrets | `redact.credential_in` | Refuses a value by its field name or a known key shape; the API also refuses known secret values. |
| Chat | `assistant.py`, `lib/assistant.ts` | Action `schedule`; SCHEDULES in LIVE STATE. The guide named the trigger field `cron`; it is `schedule`. |
| Web | `ScheduleDialog`, `ScheduledPage`, `ScheduleLine`, `lib/schedules.ts`, `styles/schedules.css` | Card line, editor "Starts" row, More > Scheduled, two palette commands. |

## Which times run

`<home>/state/schedules.json` keeps, per pipeline, the timing and the moment since when it counts:
when it was set, its timing changed, or it was resumed. No time at or before that moment runs, now
or after a restart.

- Resuming never replays the paused time, whatever `catchup` says.
- Moving 9:00 to 8:00 at 10:00 doesn't start a run for today's 8:00.
- A schedule set at 20:00 whose first time passes with the computer off does run when Agentline
  opens (`catchup: latest`). Before, a schedule that had never fired caught up nothing.
- The API notes the moment of the click; the loop notes edits it finds in the files, also ones made
  while the engine was off (then the moment is the start of the engine).
- With no state file (the first start after an upgrade) everything catches up as before.
- Daylight saving is as in phase 8c: a time that doesn't exist runs shifted by the gap, a time that
  happens twice runs once.

## Decisions

- The moment lives in a state file, not in the pipeline file (people read that one, and hand edits
  wouldn't set it) and not in the ledger (a migration for a few bytes of local state).
- A pipeline that starts from a webhook or Jira is replaced only with `replace: true`; the dialog
  has a checkbox for it and the API answers 409 without it.
- A pipeline that starts from a text or a chat can't be scheduled without that text.
- An expression the form can't show stays as written; it changes only when someone picks another
  choice or types in the cron field under Advanced.
- The editor's button is off while it has unsaved changes: the dialog writes the file itself.
- The dialog's dates are in the schedule's timezone, plus "your time" when that differs. The card and
  the Scheduled page use the viewer's timezone.
- Only a schedule's own runs count as its "last scheduled run", among the newest 500 runs.

## Not done / limits

- One schedule per pipeline, the same input every time (no "yesterday's date"; prompts can read
  `{{payload.scheduled_for}}`).
- No "last day of the month": days 29 to 31 skip the months without them, and the dialog says so.
- A saved schedule is noticed within 30 seconds, so a first run due sooner can start that much late.
- A comment next to the old cron line (`# 02:00 every day`) is kept and may no longer be true.
- Scheduled runs that wait for an approval pile up; nothing skips a run because the last one waits.
- Sentences are in English; only the clock follows the browser's locale.
- Checked in the demo Studio with a stand-in AI (one real minute schedule fired with its input) and in
  tests with a fake clock. Not tried: the Mac app's own window, a real multi-day pause, Windows.
