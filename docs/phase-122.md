# Phase 122: between two tries

Approach: Direct (display only).

With longer waits between tries (phase 121) the state in between is seen more often. It had a red cross, and the page
didn't say what went wrong. The UI now shows it as its own status, `retrying` (`shownStatusOf`, `shownStatus`): neutral,
with the reason when it is plain (`retry_reason` in `GET /api/runs/{id}`, from `known_failure`).

Tried in the demo with a stand-in provider that answered 429 with `Retry-After: 8`: the run said so and went on by itself
after about 10 seconds.
