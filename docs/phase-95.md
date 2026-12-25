# Phase 95: start when a file arrives in a folder

Approach: Spec Kit (`specs/025-start-on-new-files`), Lane 2, written by hand and built under the user's
blanket permission of 2026-12-23; for review.

| Area | Files | Notes |
|---|---|---|
| Pipeline format | `pipeline/spec.py`, `validate.py` | `trigger: {type: folder, folder, into, input, enabled}`. Old files are unchanged. |
| Engine | `folders.py` (in `serve` and `worker`) | Looks every 5 s. State in `<home>/state/folders.json`. |
| API | `api/folders.py` (`/watches`), `api/triggers.py` | `triggers.py` is the writing of one pipeline's trigger, shared with schedules. |
| Import | `bundle.py` | An imported folder trigger is paused. |
| Chat | `watch_folder` | WATCHED FOLDERS in LIVE STATE. |
| Web | `FolderDialog`, `TriggerDialog` (the frame of both dialogs), `ScheduledPage`, `ScheduleLine`, `lib/watches.ts` | |

## Decisions

- Polling, not file-system events: works on network drives and needs no dependency.
- A file is known by its name. Edited in place: no new run. Gone and back unchanged: no new run.
  Gone and another one under its name: a new run.
- The run is submitted first (key: pipeline, name, content), then the file is noted. The key makes
  the second submit after a stop harmless.
- The folder isn't touched: no "done" sub-folder, nothing renamed.
- A pipeline can't watch the folder one of its `file.save` steps writes to, nor Agentline's own data
  folder. Two pipelines that feed each other aren't found; three runs at a time is the only limit then.
- Folders in the home folder are written as `~/...`, so a shared pipeline has no user name in it.
- The files' text is untrusted, like a web page's: the guide's advice to keep an approval before a
  step that acts applies.

## Limits

- Sub-folders, pictures and several files in one run aren't supported.
- "Five failed in a row" looks at the most recent 500 runs of all pipelines.
- Tested with a stepped loop and in the demo studio (Chrome, a real PDF). Not tried: a network drive,
  the macOS permission question for Documents in the built Mac app, Windows.
