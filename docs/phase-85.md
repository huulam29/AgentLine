# Phase 85: a pipeline as a list of steps

Approach: Spec Kit (specs/017-steps-view, written by hand). Lane 1.

- Editor tabs are now **Steps | Graph | YAML | Lessons**. Steps opens by default for a simple line
  (`isChain`), Graph for the rest; the last choice of the two is kept (`lib/prefs.ts`).
- `lib/steps.ts` holds the edits. `insertStep` rewires the edges and fills `in:` and the prompt
  with the output of the step before (past approvals, which only say yes). `moveProblem` gives the
  reason a step has to stay. `removeStep` joins the neighbours.
- The editor toolbar has **Run** (needs saved changes and no issues) and shows the pipeline's
  title; file paths moved to tooltips.

## Not done / limits

- Decisions, loops and parallel steps can be read here but are edited in the graph.
- Moving a step doesn't rewrite what it reads; a move that would break a read is refused.
