# Phase 121: tries that can work

Approach: Direct (a bug fix).

**Diagnosis.** A step is tried three times, about 1 and 2 seconds apart. "Too many requests" is counted per minute, and
Wi-Fi needs several seconds after a sleep, so all three tries were used up before the cause could go away and the run
failed.

**Fix.** `RunnerError.retry_in` says how long the cause needs; the scheduler waits at least that long, three times as
long before the third try, at most 2 minutes:

| Cause (direct model calls) | Before try 2 | Before try 3 |
| --- | --- | --- |
| 429, too many requests | 15 s | 45 s |
| 429, 503 or 529 with `Retry-After: n` | n | 3n |
| other 5xx, no connection | 5 s | 15 s |
| a program on this computer isn't answering | 1 s | 2 s (as before) |

The number of tries is the same. The run page says that the step is tried again by itself. A step with several tasks uses
the longest wait of its failed tasks. The Chat, Claude Code and Codex are not changed.

Checked with tests on a stand-in provider; no real provider's limit was reached.
