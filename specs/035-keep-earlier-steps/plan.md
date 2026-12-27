# Implementation Plan

**Lane 2**: Q1 yes (changes API, Chat `ask_changes`), Q2 no, Q3 no, Q4 yes (scheduler), Q5 yes; override 5.
No change to the ledger schema, the states or the allowed transitions.

- `tryagain.kept_steps(app, tx, run)` -> `{step: its done execution}`: which steps are safe to keep.
- `Scheduler.submit(..., reuse=)`: after the start steps are made, each ready step in `reuse` goes ready -> running -> done
  in the same transaction through `complete`, with the earlier result, `detail.kept_from` = the earlier run. That makes
  the next steps ready, until none in `reuse` is. The earlier execution is read again inside the transaction.
- `App.submit_sync`, `preflight.submit_sync` pass it on. `usual.py` leaves such runs out.
- Web: `Changes.kept`, the sentence and the tick in `AskChanges.tsx`, a line on the step.

**Constitution check**: a step's result and what it unblocks still commit together, fenced; no effect is repeated or
skipped, since steps with effects are never kept.
