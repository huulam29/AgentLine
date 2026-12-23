# Implementation Plan: Make a Pipeline from Nothing

**Branch**: `phase-92-form-builder` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Triage

Lane: 2. Score 4/5: Boundary YES (`title:` in the pipeline format, two API routes, two Chat actions),
Ambiguity YES (what renaming means), Duration YES, Blast radius NO (nothing in the engine's run path),
Review cost YES.

## Constitution Check

- Durability: `title` is never read by the scheduler, and isn't in the structure hash. Pass.
- People decide: a copy never keeps an automatic trigger; an email without approval is the
  person's own choice and is said plainly. Pass.
- Secrets: a task or question that looks like a credential is refused, as schedules do. Pass.
- One engine: the result is a plain YAML file; no new dependency. Pass.
- Testing: fakes only. Pass.

## Design

1. `pipeline/spec.py`: `title` on `PipelineSpec` and `NodeSpec`. `roundtrip.py`: writes `title` after
   `name:` / `type:`, and writes `start.fields` in the given order, comments moving with their entry.
2. `scratch.py`: builds the pipeline text and `prompts/write.md`, validated in a temporary folder;
   `duplicate()`. `api/makepipeline.py`: the two routes. `GET /pipelines` adds `title`, `step_titles`.
3. Web `lib/titles.ts`: the titles the pipeline list brings; `pipelineTitle` and `stepTitle` read it,
   so every page follows.
4. Web `lib/questions.ts` (keys, uses, reorder, one box or several, add to instructions),
   `components/QuestionsEditor.tsx` (list, dialog with `<StartForm>` preview), used by the editor and by
   `components/StartFromScratch.tsx`.
5. Web `lib/undo.ts`: snapshots of the model and the instruction files, typing in one place merged.
   After a save, earlier snapshots lose their file positions (`chain_index`, `prev_id`).
6. `lib/steps.ts duplicateStep`; the inspector's name box sets `title`; the id moves to Advanced, where
   changing it keeps the output's name (`out:`), so references hold.

## Risks

- A display title in some places and the name in others: chat apps, the CLI and the Problems page keep
  the name for now (docs/phase-92.md).
