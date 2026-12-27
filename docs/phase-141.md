# Phase 141: run a list again

Approach: Direct (Lane 0, score 1/5: only the size of the diff; phase 125's Run again, for a list).

A list that has ended has **Run again**. It opens Run a list with the same rows, columns and shared
answers, and nothing starts before Start. Rows can't be edited there; a new file or paste replaces them.

- `GET /api/lists/{id}/again` gives `{pipeline, title, rows, mapping, shared}`.
- Which column answered which question was never stored. It is worked out: the column whose cells
  give the answers that the rows have, the one with the matching name first. So a list from before
  this phase, or one matched by hand, opens the way it ran, without a change to the ledger.
- Rows that were left out come along (the reason may be gone); rows deleted for good don't.
- The rows are as stored, so redacted: a key in a cell comes back as its placeholder.
- The Chat's `list` action has `op: "again"`.
