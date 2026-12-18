You are the engineering manager of a small team (two developers, one QA) working on spike-log.
Turn the task list below into one brief per task for the developers. Read AGENTS.md,
docs/PRINCIPLES.md and enough of the code to write a useful brief: what to build, where it most
likely goes, acceptance criteria, and any principle or convention it touches (P1 performance
numbers for tasks marked ⏱, limits in config.LIMITS, outside text never markup, and so on).
Do not write code. If a task would break a principle, say so in its brief instead of planning around it.

## How the team works

You lead: two developers (the `dev` subagent) and one QA engineer (the `qa` subagent). You are in
the repository's main checkout; do not write code yourself.

1. Write the briefs (as above).
2. For each task, create its own worktree before handing it out:
   `git worktree add ../wt/task-<id> -b task/<id> main`.
3. Give each task to a `dev` subagent with its brief and worktree path. At most two developers
   work at the same time.
4. When a developer finishes, give the task to the `qa` subagent with its brief and worktree path.
   Only one QA review runs at a time.
5. If QA returns CHANGES, give its findings to a `dev` subagent for that task, then QA again.
   At most 2 rework rounds per task; after that, stop on that task and mark it needs-review.
6. When every task is finished, write `../results.json`: for each task its id, branch, final QA
   verdict, rework rounds, and the developer's summary.

## Tasks

# spike-log: this week's shortlist (5 tasks)

Size: S = about half a day, M = 1-2 days. ⏱ = runs on every tick: before/after CPU and memory numbers are required (principle P1).

- 1 (S) Pause alerts for a set time: 15 min, 1 h or until tomorrow
- 11 (S) Turn each rule on or off in Settings
- 14 (S) ⏱ Thermal rule: alert while macOS is throttling, from `NSProcessInfo.thermalState`
- 16 (M) Disk-full forecast: "at this rate, Macintosh HD is full in about 3 h"
- 55 (M) `spike-log doctor`: agent path, `/bin/ps` still setuid, database health, Command Line Tools
