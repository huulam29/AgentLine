# Implementation Plan: Start When a File Arrives

**Branch**: `phase-95-folder` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

Lane 2: Q1 yes (pipeline format, API, Chat action), Q3 yes, Q4 yes (it starts runs), Q5 yes.

## Constitution check

- Durability: a run is submitted with a dedupe key (pipeline, file name, content), then the file is
  noted as handled. A stop between the two submits the same key again, which makes no second run.
- People decide: only a person (or a Chat card they confirm) chooses the folder; gates are untouched.
- Secrets: `input` is checked like a schedule's; file contents aren't logged or audited.
- Tested with throwaway folders and a stepped loop. Stdlib only, polling (no file-system events).

## Design

- `folders.py`: `check_folder`, `target_field`, `FolderState` (`<home>/state/folders.json`: what was seen
  per pipeline, problems, since when it counts), `FolderLoop.tick()`, `run_folders` in `serve`.
- `api/folders.py`: `/watches` like `/schedules`, sharing `api/triggers.py` (write one pipeline's trigger).
- Web: `lib/watches.ts`, `FolderDialog.tsx`, a section on the Scheduled page, the card and editor lines.
- Chat `watch_folder`; WATCHED FOLDERS in LIVE STATE.
