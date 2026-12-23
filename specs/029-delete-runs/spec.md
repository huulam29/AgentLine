# Feature Specification: Delete a Run for Good

**Feature Branch**: `phase-100-delete-runs`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

People put contracts, customer letters and notes about colleagues into a run. Today a run can be archived,
which only hides it. The only way to remove what was pasted is to delete the whole data folder.

## User story

I pasted the wrong customer's file. From the run's menu I choose **Delete for good**, read what goes and what
stays, and confirm. The run is gone from every page, and its text is gone from Agentline's data.

## Requirements

- **FR-001**: One run, or several selected ones, can be deleted from the Runs list and the run page, after a
  confirmation that says it can't be undone and what is not covered.
- **FR-002**: Only a run that has ended, with no step or AI check still working on it.
- **FR-003**: Removed: its input, every step's output, attachments and transcripts, errors, messages, journal,
  ratings, comments, name and search text, its Problem, failure analysis, review and probes, and its row's
  data in a list. An output another run also has stays for that run.
- **FR-004**: Kept: that a run existed (pipeline, times, status), what it cost, and who did what when. So the
  month's budget, the numbers of other runs and the audit log stay right.
- **FR-005**: Nothing starts again because a run was deleted (a file in a watched folder, a webhook, a row).
- **FR-006**: A crash halfway never leaves a run that looks whole but isn't; what is left over is removed at
  the next start.
- **FR-007**: Same in the Chat (`run_delete`), as a card the person confirms.

## Not covered, and said so in the confirmation

Files the run saved, email it sent, Chat conversations, and backups made earlier.

## Clarifications (decided here, open to the reviewer)

- *Why no Recently deleted?* The point is that the text is gone. Archive is the way to put something aside.
- *Why keep costs and the audit log?* The budget must hold, and approvals must stay traceable
  (constitution II). Free text in audit rows (comments) goes.

## Out of scope

Deleting by age automatically; the CLI; overwriting the disk (SQLite is asked to zero what it frees).
