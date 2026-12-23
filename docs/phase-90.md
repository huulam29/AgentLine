# Phase 90: the result first, and comparing two runs

Approach: Spec Kit (specs/022-compare-and-read-results, written by hand). Lane 1.

- **Run page** (`RunView.tsx`): one column, no side panel. `lib/runPage.ts` decides what leads
  (`runLead`), the steps with their state and "Step 2 of 4". `RunSteps.tsx` is the list or graph with
  one step's details; the choice is kept in `prefs`.
- **Artifacts** are read once: `lib/artifacts.ts` keeps them by content hash across polls.
- **Compare** (`#/compare/<a>/<b>`): `lib/compare.ts` is pure (word differences, parts, versions, the
  sentence); `ComparePage.tsx`, `CompareDialog.tsx`. `GET /api/runs/{id}/compare-with`,
  `GET /api/history/compare`, Chat `compare_runs`.
- Nothing records which run a "Try again" came from: it is found by its input, among the 50 runs
  before it. Which version of the pipeline a run used follows from the times of the saved versions.
- **Print**: `@media print` in `styles/run-page.css`, light colors while printing.

## Not done / limits

- Edits made outside Studio have no known time, so the page says "may have used".
- The Mac app has no print window; the button is hidden there.
