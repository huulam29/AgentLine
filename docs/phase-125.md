# Phase 125: go on from a run

Approach: Spec Kit (specs/031-go-on-from-a-run), Lane 1 (a new user-facing capability).

- **Run again** opens Start a run with an earlier run's answers.
- **Use in another pipeline** opens it with a finished run's result in the box that takes the most text.
- Web only: `lib/startWith.ts`, `components/RunNext.tsx`, `components/StartRun.tsx`. The answers are held in memory, so
  a reload loses them, on purpose: they can hold a whole document.

Checked in Chrome on the demo studio: running again sends the same input, all nine example pipelines get the result in
a sensible box (a pipeline that asks for a file name gets it there too, and the line says so), Cancel stays on the run,
and nothing scrolls sideways at 390 px.
