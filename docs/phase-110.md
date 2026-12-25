# Phase 110: a schedule that keeps failing says so

Approach: Direct.

A schedule whose runs all fail went on without a word where schedules are shown. `GET /api/schedules` now counts the
latest scheduled runs that failed in a row (`last_run.failed_in_a_row`), and the Scheduled page and the pipeline's card
say "The last 12 runs failed", next to Pause. Runs started by hand don't count.

Left for a decision: pausing such a schedule by itself, as a watched folder does after five failed runs. A schedule is a
promise to run, so stopping one unasked is the owner's call.
