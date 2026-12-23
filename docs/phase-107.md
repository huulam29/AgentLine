# Phase 107: months of use

Approach: Direct (measured on a throwaway studio filled with 5,000 runs, 555 of them failed).

## Found and fixed

- **The Problems list didn't answer within 100 seconds.** Every page asks for it in the background. For each failed run
  it read every problem file again (500 runs x 500 files), also in 1.0.0. `IssueStore.sync` reads them once now: 0.07 s.
  Titles and summaries are made only for new or repeated failures.
- The run conversation loop and the Problems list held a write transaction just to read.

## Measured, one request at a time

| Request | 5,000 runs |
| --- | --- |
| runs list, search, latest | 6-35 ms |
| approvals, schedules, pipelines | 5-30 ms |
| Insights, 30 / 90 days | about 0.2 / 0.4 s |
| delete 100 runs | 4 s |
| engine at rest, no page open | 3.4% of a core (2.6% with an empty studio), 37 MB |

## Tried and dropped

Filtering the conversation loop's runs by `updated_at` in SQL: without an index it was slower than reading the newest
200 per status. Most of the load at rest is the worker looking for work ten times a second, as in 1.0.0. Making it
wake up only when there is work would touch the durable core, so it is left for a decision.
