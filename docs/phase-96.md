# Phase 96: Recently deleted, and names people gave

Approach: Spec Kit (`specs/026-recently-deleted`, Lane 1, written by hand) for the first part, Direct for
the rest. Built under the user's blanket permission of 2026-12-23; for review.

- **Recently deleted.** `trash.py`, `api/deleted.py`, `DeletedPipelines.tsx`, Chat `deleted_pipeline`. The
  files are moved to `<home>/deleted/` (on another disk: copied in full, then removed); nothing is
  cleaned up by itself.
  A restored pipeline starts by itself again if it had a schedule or a folder: times and files from
  before the restore don't run. Its own place and name must be free.
- **Names.** `words.shown_name(app, flow, node)`: Problems and chat apps say the `title:` of a pipeline and
  its steps, else the name in words. Commands (`/run <pipeline>`) and triage reports still use the name.
- Not done: the editor still writes a new step without a blank line before it (looks only).
- **`web.read`** hangs up on a server that trickles its headers (the limit of phase 93).
- **Test suite:** `scripts/test_parallel.sh` runs nine parts; 48 s became 39 s here, same tests.
