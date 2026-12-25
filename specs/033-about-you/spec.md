# Feature Specification: About You and Your Work

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

Every pipeline asks the AI to write something, and every time I correct the same things: British spelling, no
exclamation marks, we are a bakery and not a "solution". I want to say it once.

## Requirements

- **FR-001**: Settings > General has one text, "About you and your work". Every AI step of every pipeline gets it, and so
  does the Chat. It counts from the next step on, without a restart.
- **FR-002**: Empty (the default) adds nothing at all to any instructions.
- **FR-003**: A step's own instructions win over it, and so does what a person asks for now ("Ask for changes").
- **FR-004**: At most 4,000 characters, since every AI step pays for it. A longer text is refused with a reason.
- **FR-005**: Ask for changes has "Remember this for every pipeline", which adds the words as a line. The same line
  isn't added twice.
- **FR-006**: The page says that the text goes to the AI provider.
- **FR-007**: A run records that a step had it (`about_you` in the step's detail).
- **FR-008**: The Chat can change it (`about_you`), with a card to confirm like every change.

## Decided here, open to the reviewer

- *One text per data folder, not per person*: runs belong to the engine, and most installs have one person.
- *No switch per pipeline*: it would be a new field in the pipeline format. A step can say "ignore the notes about the
  person" in its own instructions, which win.
- *AI routers don't get it*: they pick a label and write nothing.
- *Coding steps get it too*: "every AI step" is easier to understand than a list of exceptions.

## Out of scope

Several named profiles; learning the text from past corrections.
