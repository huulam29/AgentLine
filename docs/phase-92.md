# Phase 92: make a pipeline from nothing

Approach: Spec Kit (specs/023-form-builder, written by hand). Lane 2.

- **Titles**: optional `title:` on a pipeline and on each step (one line, 120 characters). It only
  changes what people read; `name:` and ids stay, so runs, schedules, lessons and `{{step.field}}`
  hold, and it isn't in the structure hash. Web: `lib/titles.ts` (`rememberTitles` with the pipeline
  list, then `pipelineTitle`, `stepTitle`, `nodeTitle`).
- **Start from scratch**: `scratch.py`, `POST /api/pipelines`, `StartFromScratch.tsx`. Validated in a
  temporary folder first; nothing is written unless it can run.
- **Copy**: `POST /api/pipelines/{name}/duplicate`; own files, without the lessons, always manual.
- **Questions**: `lib/questions.ts` (pure) and `QuestionsEditor.tsx`. A key is made once from the first
  label. The round trip writes `start.fields` in the order shown, comments included.
- **Undo**: `lib/undo.ts`. Snapshots of the model and the instruction files; `rebase` gives an older
  snapshot the file positions of the last save, so comments survive.
- **Shared parts**: `Modal.tsx` (focus kept inside, back to the opener) and `RowMenu.tsx`.
- Changing a step's id (Advanced) keeps its output's name, so what reads it still works.

## Not done / limits

- Chat apps, the CLI and the Problems page still show the name made from `name:`, not the title.
- "If ... then ..." in the Steps view.
- Undo doesn't reach the YAML tab, which has the text box's own undo.
