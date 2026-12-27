# Phase 139: one answer from a whole list

Approach: Direct (Lane 0, score 1/5: only the size of the diff; it extends phases 89 and 125).

A list gave 20 results and no way to go on with them but copying each one. Its page now has **Use
the results in another pipeline**: `GET /api/lists/{id}/together` puts the results of the finished
rows under a heading each, and Start a run opens with that text in the box for the longest answer.

- Only runs that are **done** count: not a draft that waits for approval, nor a rejected one. The
  line in Start a run says how many results it holds.
- A row's heading is its first cell when that is short (a file's name, a product), else the run's name.
- Over 200,000 characters it says so and points to the Excel file. It is never cut without saying so.
- Results are redacted, like in the Excel file (the same code reads both).
- The template `combine-texts` (**One overview from many texts**) is made for it: every point names the
  text it comes from, and differences are listed, not decided. Its prompt was not tried on a real model.
- Nothing starts by itself. The Chat's `list` action has the same as `op: "use"`.
