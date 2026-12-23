# Phase 113: a background job always leaves its reason

Approach: Direct (a bug fix; found because a test failed once in a final check).

When a background AI job (failure triage, run review, probe) timed out, failed or was skipped, the job row was closed
first and the reason written to the run's record after. An engine stopping between the two left the record "queued" for
good. Both writes are one uninterrupted call now (`JobRunner._end_without_result`). A power cut between them can
still do it.
