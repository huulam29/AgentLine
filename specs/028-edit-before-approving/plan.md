# Implementation Plan: Edit Before Approving

**Branch**: `phase-99-edit-before-approving` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Lane 2**: Q1 yes (approve API, Chat `gate`), Q2 no, Q3 no, Q4 yes (approvals, what later steps read), Q5 yes;
override 5. No ledger schema change: a new artifact, `executions.result_ref` of the step, and a link with
direction `edited`.

- `gateedits.py`: `editable(app, tx, run, gate)` -> `{step: hash}`; `apply(app, tx, run, gate, edits, who)`.
- `App.approve(..., edits=)` calls `apply` before `deliver_event`, in the same transaction. The update is
  fenced: status `done` and the hash the edit started from.
- `App.lineage`: an `edited` link replaces that output in `writes`, with `edited: {by, at, from}`.
- Web: `EditOutput.tsx` (recursive fields), `lib/edits.ts` (pure); `GateDecision`; a line under the result.

**Constitution check**: the only state written is what the approval already unblocks, in its transaction;
a done step's status never changes. Tests first for FR-002 to FR-005.
