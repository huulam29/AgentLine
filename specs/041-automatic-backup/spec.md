# Feature Specification: A Backup Every Day

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

Back up now works, but I never think of it. When the computer breaks, so do my pipelines and results.

## Requirements

- **FR-001**: Settings > General > Backup has a switch: back up once a day into a folder I choose. It starts off.
- **FR-002**: The page says to choose a folder that goes to another place (a cloud folder, a second disk), because a backup
  on the same disk is lost with it.
- **FR-003**: The last 7 are kept. Only files that this made, told by their exact names, are ever removed, and only after
  a new backup was written.
- **FR-004**: API keys are never in it.
- **FR-005**: Turning it on makes a backup at once, so that I see that it works. The page shows when the last one was
  made, and why one failed.
- **FR-006**: When there has been no good backup for two days, Today says so.
- **FR-007**: Deleting a run for good says that backups still have it (it already does).
- **FR-008**: The Chat can turn it on and off, on a card.

## Decided here, open to the reviewer

- *Off at first*: copies of everything in another folder are not something to do unasked, and they would outlive a run
  that a person deletes for good.
- *Seven, not a setting.*
