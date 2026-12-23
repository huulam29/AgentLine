# Feature Specification: Make a Pipeline from Nothing

**Feature Branch**: `phase-92-form-builder` (phase 92)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

A person without a coding background can start from a template, but if none fits they need the Chat
or the pipeline file. The start form's questions can only be changed there too, steps are named by
ids, a slip in the editor can only be undone by discarding everything, and a pipeline can't be
copied or renamed.

## Clarifications (decided by the builder)

- **Renaming is a display title**, for steps and for pipelines. A step's id is what runs, reviews,
  lessons and `{{step.field}}` refer to; a pipeline's `name:` is what runs, schedules, costs and
  history refer to. Changing them would cut those links. `title:` changes what people read.
- **A question's key is set once**, from its first label, when the questions are saved.
- **A copy never starts by itself**: its schedule or webhook becomes "started by hand".
- **Start from scratch makes one AI step**. More steps are one click away in the Steps view.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start from scratch (Priority: P1)

1. **Given** the New pipeline gallery, **When** I choose Start from scratch, **Then** one screen asks
   for a name, what I'll give it each time, what the AI should do, whether it stops for my approval
   (on), and what happens then (nothing, save a file, send an email).
2. **When** I choose Create, **Then** the pipeline opens in Steps with nothing to fix, and Run asks my
   questions.
3. **Given** a rejected run of it, **When** I choose Try again, **Then** my feedback reaches the AI.
4. **Given** email without approval, **Then** the screen says it goes out unread.

### User Story 2 - Change the questions (Priority: P1)

1. **Given** a pipeline, **When** I choose Edit questions on the "When it runs" card or in the Start
   point panel, **Then** I add, edit, reorder and remove questions beside a live preview of the form.
2. **When** I change a label, **Then** the steps that use the answer still work.
3. **Given** a step uses an answer, **When** I remove its question, **Then** I'm told which step, and
   the question stays.
4. **When** I add a question, **Then** it is under "Put in a value", and I'm offered to add it to
   the first AI step's instructions.
5. **Given** one box of text, **When** I switch to several questions, **Then** the box stays as a
   question that `{{payload.text}}` still reads. The other way is refused while a step uses
   another answer, naming the step.

### User Story 3 - Rename, duplicate, undo (Priority: P2)

1. A step or pipeline gets a name in any language; every page shows it; nothing that refers to it breaks.
2. A duplicated step comes right after the original with its own copy of the instructions.
3. A duplicated pipeline has its own files and doesn't start by itself.
4. Cmd/Ctrl+Z undoes the last change of the editor, with Shift redoes it; in a text box the browser's
   own undo works. Buttons do the same.

### Edge Cases

- Labels with no letters or digits usable as a key ("日付") get `question_1`.
- `feedback` is reserved: that label gives `feedback_2`.
- A pipeline started by chatting has no questions; the dialog isn't offered.
- Nested or non-text template values can't be shown as a question: they stay in the template.
- Two tabs: the existing "changed on disk" check applies.

## Requirements *(mandatory)*

- **FR-001**: Optional `title:` on a pipeline and on every step: one line, at most 120 characters.
  Files without it behave as before; it doesn't change a run's structure hash.
- **FR-002**: `POST /api/pipelines` makes a pipeline from `{title, task, fields, approve, then}`; the
  result validates or nothing is written.
- **FR-003**: `POST /api/pipelines/{name}/duplicate` copies the pipeline and its files, not its lessons.
- **FR-004**: Saving questions through the model keeps comments and writes them in the order shown.
- **FR-005**: Create, duplicate and rename are in the pipeline history; create and duplicate write an
  audit row naming who did it.
- **FR-006**: Chat actions `duplicate_pipeline` and `rename_pipeline`; creating and changing questions
  stay the `pipeline` action.
- **FR-007**: "If ... then ..." steps in the Steps view are out of scope.

## Success Criteria *(mandatory)*

- **SC-001**: From the gallery to a started run without the Chat, the file view or typing `{{`.
- **SC-002**: A generated file passes validation for every combination of question kinds, approval and
  follow-up (test).
- **SC-003**: Every packaged template survives a questions edit with all its comments (test).
