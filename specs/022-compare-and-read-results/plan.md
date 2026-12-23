# Implementation Plan: The Result First, and Comparing Two Runs

**Branch**: `phase-90-compare-runs` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Triage

Lane 1, score 3/5. Q1 YES (two new read-only routes, one Chat action), Q2 NO, Q3 YES, Q4 NO (approve,
reject and retry keep their code and only move on the page), Q5 YES.

## Constitution Check

Read-only server changes, no ledger or pipeline format change, no new dependency, no new effect.
Payloads and results are the already redacted ones the run API gives. Pass.

## Design

1. **Run page**: `lib/runPage.ts` decides what leads (`runLead`), the steps with their state
   (`runSteps`) and the progress line (`progress`). `RunView.tsx` is the page, `RunSteps.tsx` the
   list / graph and a step's details, `RunGraph.tsx` the graph.
2. **Artifacts** are content-addressed: `lib/artifacts.ts` keeps the last ones by hash, shared by the
   result, the approval, step details and Compare.
3. **Print**: `@media print` in `styles/run-page.css`; the light theme is set for the print.
4. **Compare**: `lib/compare.ts` (pure): values as text, word differences on `lib/diff.ts`'s LCS,
   parts, versions, the sentence. `ComparePage.tsx`, `CompareDialog.tsx`, `styles/compare.css`.
5. **Server**: `tryagain.compare_with` (the tried-again original is found by its input: the same
   without the newest feedback; nothing recorded it) and `GET /history/compare`.
6. **Which version a run used**: the newest saved version not younger than the run. `flow_hash` only
   covers steps and their connections, not instructions, so it is the fallback, not the answer.

## Risks

- Edits made outside Studio are recorded at the next save, so the time of such a change is unknown:
  the page says "may have used".
