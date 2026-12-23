# Phase 86: write and try a step

Approach: Spec Kit (specs/018-write-a-step, written by hand). Lane 2.

- Instructions kept in files are edited in the inspector. The editor holds their text
  (`StepTextContext`) and sends it with the model; `base_files` is the conflict check.
- `trystep.describe` finds a step's inputs by the name of the step that makes them, in the newest
  runs, so it also works for a step that never ran.
- `probe.replay` does the work. A try has no run: its cost is on its job (Settings > General, "Step
  tried in the editor"), **not** in Costs, which counts runs.
- `GET /history/show` has `files` (what differs from now). Files added after a version stay when
  it's restored.

## Not done / limits

- Steps in a code repository, and `for_each` steps using `{{each.…}}`, need a run.
- A try with Claude Code or another program uses its tools for real; the dialog says so.
- Renaming an output field doesn't rename it where later steps use it.
- Tried with the demo's stand-in model and fakes only, not a real provider.
