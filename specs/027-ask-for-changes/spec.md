# Feature Specification: Ask for Changes

**Feature Branch**: `phase-98-ask-for-changes`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

A result is often nearly right: "shorter", "leave out the prices", "friendlier". Today a person has to
reject it, then press Try again; a finished run can't be changed at all; and the AI is told only the
comment, not the text it was about, so it writes something new instead of changing what was there.

## User stories

1. **At an approval (P1).** I read the draft, type "shorter, and mention Friday", press **Ask for changes**.
   A new run starts, and I land on it. The AI changes its last draft; it doesn't start over.
2. **On a finished run (P1).** The result is there, and I want it different: the same box, under the result.
3. **With pipelines I already have (P1).** It works without editing their instructions.
4. **From the Chat (P2).** "Make the last weekly update shorter" proposes the same action.

## Requirements

- **FR-001**: One step, `POST /runs/{id}/changes {feedback, node?}`, for a run that waits at an approval, is
  done, or was rejected. The words are required.
- **FR-002**: At an approval it rejects that approval, with the words as the reason, by the same rules
  (approvers, audit) as Reject. What would refuse the new run is checked before anything is rejected.
- **FR-003**: The new run has the same input plus `feedback` and `last_result` (what the AI steps behind the
  result wrote, by step). The old run stays as it is.
- **FR-004**: An AI step whose own last result is there is given it, as text to change and not as
  instructions, on its first pass. When no step of the pipeline reads `payload.feedback`, that step is
  given the words too. An instruction that names `payload.last_result` itself gets nothing added.
- **FR-005**: Try again on a rejected run gives the AI its last result as well.
- **FR-006**: The person is told which steps that act (send, save, post) run again, before starting.
- **FR-007**: `last_result` is never asked for in a form, is not part of a run's title or search text, and
  doesn't stop Compare from finding the earlier try.
- **FR-008**: Audited with the person's name; Chat action `ask_changes`.

## Clarifications (decided here, open to the reviewer)

- *Change the text in place, or a new run?* A new run: runs are records, and both can be compared.
- *A very long result?* Over 60,000 characters it is left out whole: half a text would come back as
  half a text. The step still gets the words.
- *A run of a list?* Not offered: its answer belongs to a row of the list, and a new run would not.
- *A pipeline without an AI step?* Not offered: nothing in it could follow the words.
- *Steps that ran for each item?* They get the words only when nobody else reads them, and no last result.

## Edge cases

Two people decide at once (the second gets "no approval is waiting"); the new run can't start after the
rejection (the run shows Try again with the words filled in); the pipeline changed or was deleted since
(it runs as it is now, or isn't offered); an input that isn't a set of fields (not offered).

## Out of scope

Chat apps (`/again` keeps working, and gains the last result), changing only one step of a finished run.
