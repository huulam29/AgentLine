# Phase 120: the computer sleeps during a step

Approach: Direct (a bug fix, with a test that fails without it).

**Diagnosis.** A step holds a lease that it renews every 10 seconds; one that isn't renewed for 30 seconds belongs to a
dead worker and runs again. After a sleep every lease has run out, also those of steps still running in this process.
Whichever came first on waking won: the renewal, or the look for dead workers. In 3 of 6 tries with a frozen process the
step was started again: a second paid AI call. (Its result was never recorded twice; the fence prevents that.)

**Fix.** The look notices the gap (`Worker._reaper`) and waits one and a half renewal intervals before it takes any
lease. After the fix: 6 of 6 ran once. A worker that really died is still found, up to 15 seconds later after a sleep.

Tried by freezing the process (`SIGSTOP`), not with a real sleep. An AI call whose connection broke during the sleep
still fails and is tried again, as before.

Also in this phase: all 186 API addresses were asked without signing in (only the sign-in check, the health check, the
webhooks and chat images by their unguessable id answer), and 988 odd names and bodies gave no server error.
