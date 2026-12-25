# Feature Specification: Teach a Step from Your Correction

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I correct the draft before I approve it, and next week I correct the same thing again. The app has both versions, the
AI's and mine. It should offer to keep what I meant.

## Requirements

- **FR-001**: Under a result that a person edited before approving, "Teach this step" compares the two versions and
  suggests one rule in plain words. It is one AI call, made only on that click, and it is a cost of that run.
- **FR-002**: Nothing changes until the person reads the rule, changes it if they like, and chooses "Add to the
  instructions".
- **FR-003**: The rule is added to that step's own instructions (in the pipeline file, or the text file it names),
  under one heading for such rules. The rest of the instructions stays as it was, and the change is in the pipeline's
  history.
- **FR-004**: When the edit is about this one case (a wrong name, date or fact), it says so and leaves the box empty.
- **FR-005**: The same rule isn't added twice. A rule has at most 500 characters, and can't contain a placeholder.
- **FR-006**: A step or pipeline that is gone, or a step without instructions, gives a sentence that says so.
- **FR-007**: The Chat can add a rule too (`teach_step`), with a card to confirm.

## Decided here, open to the reviewer

- *Only on request*: suggesting after every edit would cost money for edits nobody wants to repeat.
- *The step's instructions, not About you*: the edit was about one kind of text. About you is for every pipeline.
- *The person confirms every rule*: a result can hold text from anywhere, and a rule counts for every later run.

## Out of scope

Learning from many edits at once; checking a rule by running the step again (Try this step does that).
