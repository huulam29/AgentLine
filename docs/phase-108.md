# Phase 108: the same problem, once

Approach: Spec Kit (specs/030-same-problem), written and built under the user's blanket permission.

Found on the studio with 5,000 runs: Problems listed 500 rows that said the same thing, and closing them took 500
clicks. Now:

- `issues.group_of` gives the same key to problems with one title and one plain summary, both open or both closed the
  same way. Nothing new is stored, so older problems group too.
- `GET /api/issues` adds `group` and `counts.problems` (rows still open: what the badges and Today show). `PATCH` takes
  `same: true`: the status for every repeat. Closing 500 took 0.3 s in the browser.
- The page shows one row with how often and when last, and links to each run. `agentline issues` still lists each one.
- Chat: `issue` with `same`; LIVE STATE has rows with "the same N times".
- Pipelines gets a search box above nine pipelines (name and description, accents aside).

## Also checked, nothing to fix

- Backup and restore of the 5,000-run folder: same counts, same total cost, database integrity ok.
- 100 pipelines: the pages' requests answer in 3-120 ms, 5.5% of a core at rest.
