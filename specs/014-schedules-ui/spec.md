# Feature Specification: Run a Pipeline on a Schedule, Without Writing Cron

**Feature Branch**: `phase-82-schedules`

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

**Input**: The engine runs `trigger: {type: schedule}` pipelines, but Studio can't show or set a
schedule, and a scheduled run gets only `{scheduled_for, pipeline}` as input, so a pipeline that
starts from text or a form can't be scheduled usefully.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run it every weekday at 8 (Priority: P1)

Someone with no coding background opens "Run on a schedule" from a pipeline card, the editor or
the command palette, picks "Every weekday" and "8:00 AM", fills in the same form as Start a run,
and saves. The dialog reads the schedule back as a sentence with the next three dates.

1. **Given** a manual pipeline, **When** they save, **Then** the pipeline file gets a schedule
   trigger with comments kept, history has a version, and the engine follows it without a restart.
2. **Given** a schedule the simple choices can't express, **Then** the dialog says it in words
   where it can, shows it under Advanced, and saving other changes keeps it as written.
3. **Given** a pipeline that starts from GitHub or Jira, **Then** the dialog says what the schedule
   replaces, and nothing is saved until they agree.
4. **Given** an input value that looks like a password or a key, **Then** saving is refused.

### User Story 2 - Pause and turn off (Priority: P1)

1. **Given** a schedule paused from Monday to Thursday, **When** it is resumed, **Then** nothing
   from the paused days runs, now or after an engine restart; the next planned time does.
2. **When** it is turned off, **Then** the pipeline is started by hand again.

### User Story 3 - What runs next (Priority: P2)

A Scheduled page (More menu) lists every scheduled pipeline by next time: sentence, last result,
paused ones, ones that need setup. A pipeline card says "Next: tomorrow, 8:00 AM". Both say that
Agentline must be open for schedules to run.

### Edge Cases

- Daylight saving: a time that doesn't exist that day runs an hour later; one that happens twice
  runs once (existing rules of `agentline.schedules`).
- "Monthly on day 31" skips months without one, and the dialog says so.
- The computer was off at a planned time: `catchup`, in plain words under Advanced.
- A schedule changed at 10:00 from 9:00 to 8:00 doesn't run for today's 8:00.
- A schedule edited by hand in the file, engine on or off, follows the same rules.

## Requirements *(mandatory)*

- **FR-001**: `trigger.input` (a mapping) is merged into a scheduled run's payload; `scheduled_for`
  and `pipeline` always come from the engine, and naming them in `input` is an issue.
- **FR-002**: `trigger.enabled: false` pauses. Both fields apply to schedule triggers only.
- **FR-003**: Files without the new fields behave as before.
- **FR-004**: No time before a schedule was set, changed or resumed ever runs, across restarts.
- **FR-005**: API: list, one, preview, set, pause, resume, turn off. Writes go through the
  round-trip editor and pipeline history, and write an audit row naming who did it.
- **FR-006**: Values that look like credentials are refused by the validator (by name or shape) and
  by the API (also: a value equal to a known secret). Messages never repeat the value.
- **FR-007**: The Chat can do all of it with one `schedule` action, checked before it is shown.
- **FR-008**: Times are shown in the viewer's locale (12 or 24 h); the sentence names the timezone.

## Success Criteria *(mandatory)*

- **SC-001**: Schedule a text pipeline from its card without seeing "cron" or a file.
- **SC-002**: Tests cover the paused week, the restart after it, DST in both directions, and an
  unchanged custom schedule surviving a save.

## Assumptions

- One schedule per pipeline (the file format has one trigger).
