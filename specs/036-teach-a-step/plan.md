# Implementation Plan

- `teach.py`: `suggest()` reads the edited execution (`detail.edited`, spec 028) and asks the Chat's AI; `add()` writes
  the rule into the prompt, in the pipeline file through `roundtrip.apply_model` or in its text file (`steptext`),
  under `files.lock`, with a history entry before and after.
- `api/teach.py`: `POST /runs/{id}/teach {node}` and `POST /teach {pipeline, node, rule}`.
- Chat action `teach_step`. Web: `TeachStep.tsx` inside `EditedBy`.

No change to the pipeline format or the ledger.
