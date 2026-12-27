# Implementation Plan

Web only; the engine and the API don't change.

- `lib/startWith.ts`: what the next Start a run window opens with, and the pure functions that fill the form.
- `StartRun.tsx`: takes it, shows the line and "Start empty"; opens over the current page.
- `RunNext.tsx`: the two buttons; "Run again…" in the run menu (`RunList.tsx`, `RunView.tsx`).
- Chat: `start_run` with a `payload` already does both.
