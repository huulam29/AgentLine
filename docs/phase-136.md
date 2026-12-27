# Phase 136: a backup every day

Approach: Spec Kit (specs/041-automatic-backup), Lane 1.

`autobackup.py` runs `backup.create` once a day into a folder the person chose and keeps the newest 7. It is off at first:
copies of everything would otherwise outlive a run that someone deletes for good.

- Only files with exactly our names (`agentline-daily-<time>.zip`) are removed, and only after a new one was written.
- The folder is made when it is chosen, never later: with an unplugged disk, a new folder on the main disk would look like
  a good backup. A failed try says why, is repeated every hour, and shows on Today after two days.
- The time of the last good one counts, not a time of day, so a computer that sleeps at night still gets its backup.
- While the engine stops, a backup in progress is finished first; one cut off by a crash leaves a `.part` file, which the
  next one removes.

Tried with a folder on this computer only, not with a real cloud folder or an external disk.
