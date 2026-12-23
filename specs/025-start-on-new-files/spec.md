# Feature Specification: Start When a File Arrives

**Feature Branch**: `phase-95-folder`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

## User scenarios

1. **Drop a file, get a result (P1).** Someone chooses a folder for a pipeline. Each file they put in
   it later starts one run that works on the file's text.
2. **Know what happened (P1).** The Scheduled page shows the folder, the last run, files that couldn't
   be read and why, and whether it stopped.
3. **Stop it (P2).** Pause, resume, turn off; the same from the Chat.

Edge cases: files already in the folder; a file still being copied; a hundred files at once; a file
with no text; a drive that is unplugged and comes back; the app closed when files arrive; a pipeline
that fails on every file; a pipeline that saves into the folder it watches; a shared pipeline that
names a folder.

## Requirements

- **FR-001**: `trigger: {type: folder, folder, into, input, enabled}`. `into` is the start field that
  gets the text (left out: the first large text field); `input` answers the other fields.
- **FR-002**: Only files that arrive after the folder was chosen (or the watch resumed) start runs.
  Files that arrive while Agentline is closed start when it opens.
- **FR-003**: One run per file. A file that is edited in place doesn't start again. The same file taken
  out and put back doesn't either; a new file with the same name does.
- **FR-004**: A file is read when it has stopped changing. Hidden files, unfinished downloads, links
  and sub-folders are left alone. Nothing in the folder is ever changed or removed.
- **FR-005**: At most 3 runs of one folder work at the same time; the others wait their turn.
  Five failed runs in a row stop it until someone resumes.
- **FR-006**: A file that can't be read starts nothing; its name and the reason are shown.
- **FR-007**: Agentline's own data folder, hidden folders, a home folder itself and the whole disk can't
  be chosen.
- **FR-008**: Set, pause, resume and turn off exist in the API, the web and the Chat; each is audited
  and in the pipeline history. An imported pipeline's folder starts paused.

## Success criteria

- Twenty files dropped at once make twenty runs, three at a time, none twice, also when the engine is
  stopped in the middle.
- An unplugged drive that comes back starts nothing by itself.

## Out of scope

Sub-folders, moving files when done, several files in one run, pictures, watching a cloud account.
