# Phase 99: edit before approving

Approach: Spec Kit (specs/028-edit-before-approving, written by hand). Lane 2.

- **`gateedits.py`**: what the AI steps that lead into a waiting gate wrote can be corrected. The new value is
  stored as an artifact and becomes the step's output (`executions.result_ref`) in the transaction that approves
  the gate, so later steps read it and a crash leaves both or neither. Fenced by the hash the edit started from.
- **Checked** against the step's `output_schema`, else the kind of value stays. Redacted like any output.
- **The AI's version stays**: a lineage link with direction `edited`, and `detail.edited` {by, at, from} on the
  step. `App.lineage` gives one output per name, the edited one. The audit row names the steps, not the text.
- **API**: `POST /runs/{id}/approve` takes `edits: {step: {value, hash?}}`; a run's detail has
  `editable: {gate: {step: hash}}`. Chat: `gate` takes `edits`, and its card shows them.
- **Web**: `EditOutput.tsx`, `lib/edits.ts`.
- Not editable: `for_each` steps, what an action read, outputs over 1 MB, a finished result.
- Also here: deleting a pipeline moves its folder instead of copying it (phase 96).
