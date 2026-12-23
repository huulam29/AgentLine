# Feature Specification: Edit Before Approving

**Feature Branch**: `phase-99-edit-before-approving`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

The draft is right except for one name. Today a person can approve it wrong, or ask the AI for a new
version and read everything again. What they want is to fix the word and approve.

## User story

At an approval I press **Edit**, correct the text, and choose **Approve with my edits**. What is saved or
sent afterwards is my version. Later, I can see that it was edited, by whom, and what the AI had written.

## Requirements

- **FR-001**: What the AI steps that lead into an approval wrote can be edited on the run page: text, lists,
  numbers, yes/no, and the same inside tables. Nothing else about the run changes.
- **FR-002**: The edits and the approval are one transaction: later steps can never start on a version that
  was not approved, and a crash leaves either both or neither.
- **FR-003**: Only someone who may approve can edit, by the same rule.
- **FR-004**: An edited value must fit the step's declared output (`output_schema`), else keep its kind
  (text stays text). A refusal says which field, and nothing is approved.
- **FR-005**: An edit names the version it started from; when the step wrote a newer one, it is refused.
- **FR-006**: The AI's version is kept and shown on request. The audit row of the approval names the steps
  that were edited, never the text.
- **FR-007**: Same in the Chat: the `gate` action takes `edits`.

## Clarifications (decided here, open to the reviewer)

- *Only AI steps?* Yes. What an action read (a page, a file) is a fact about the world, not a draft.
- *Results made per item (`for_each`)?* Not editable: later steps match them to their items.
- *A result too long to show whole?* Not editable, since only a part would come back.
- *Does the AI learn from the edit?* Ask for changes later uses the edited text as the last result. Nothing
  else reads it.

## Out of scope

Editing on the Approvals page, in chat apps or the CLI; editing a finished result (save it and edit the
file); adding rows to a table.
