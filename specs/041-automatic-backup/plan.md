# Implementation Plan

- `autobackup.py`: settings and last outcome in `<home>/state/autobackup.json`; `AutoBackup` loop in `serve` (a look a
  minute; a day after the last good one, an hour after a failed one); `backup.create` does the work.
- `GET|PUT /api/app/autobackup` (PUT on the engine's own machine only, like Back up now); Chat `auto_backup`.
- Web: `BackupDaily.tsx` in Backup, a line on Today, a sentence when deleting.
