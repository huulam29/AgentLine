# Feature Specification: The Result First, and Comparing Two Runs

**Feature Branch**: `phase-90-compare-runs`

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

**Input**: "The result comes first ... Compare two runs" (product brief, phase 90).

## Context

The Run view led with a graph. What a run produced sat in the "Run details" side panel, which starts
folded on a phone, so a person without a technical background opened a finished run and saw boxes.
And after "Try again" there was no way to see whether the second answer was any better.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The run page answers "what now?" first (Priority: P1)

1. **Given** a finished run, **When** I open it (also at 375 px), **Then** the first thing on the page
   is its result, with Copy, Save, Print and a rating.
2. **Given** a run that waits for approval, **Then** I first see what I'm approving, with Approve and
   Reject.
3. **Given** a failed run, **Then** I first read which step failed, why in one sentence, and what I
   can do.
4. **Given** a run that is going, **Then** I read "Step 2 of 4: Summarize", what that step does and
   for how long it has worked.
5. **Given** any run, **Then** its steps are a plain list below; "Graph" is one click away and the
   choice is remembered.
6. **Given** any run, **Then** conversation, triage, review, inputs and outputs of each step, history,
   report, feedback, retry and costs are all still reachable from the page.

### User Story 2 - Compare two runs (Priority: P1)

1. **Given** a run, **When** I choose "Compare with..." in its menu, **Then** the run before it is
   suggested, or the run it was tried again from.
2. **Given** the Runs list, **When** I select two runs, **Then** I can compare them.
3. **Given** two runs, **Then** one sentence says what differs, and below it I see the result and the
   input part by part, with the words only one run has marked, and facts about both.
4. **Given** the pipeline was edited between the two runs, **Then** the page says so and can show what
   changed.

### User Story 3 - Take the result along on paper (Priority: P2)

1. **Given** a finished run, **When** I choose "Print or save as PDF", **Then** the print has the
   title, the date and the result, on white, without the app around it.

### Edge Cases

- A run without a result (failed, still going): its side says so; the rest is still compared.
- A rejected run is compared by what was rejected.
- Runs of different pipelines can be compared; the sentence says they are different pipelines.
- Texts that share almost nothing: marking every word helps nobody, so the page says "Written
  differently throughout" instead.
- Very long texts: the comparison stays bounded and falls back to whole lines.
- No pipeline history, or a version that can't be told for sure: the page says what it knows.

## Requirements *(mandatory)*

- **FR-001**: The run page has no side panel; the main content is one column.
- **FR-002**: Simple pipelines open on Steps, branching ones and `for_each` on Graph (Steps on a
  phone); the person's last choice wins.
- **FR-003**: A poll of an unchanged run reads no artifact again.
- **FR-004**: `#/compare/<a>/<b>` shows the older run first, whatever the order in the address.
- **FR-005**: Differences are marked with an underline and a tint, never with color alone.
- **FR-006**: `GET /api/runs/{id}/compare-with` suggests the other run.
- **FR-007**: `GET /api/history/compare` gives the files that differ between two versions.
- **FR-008**: Chat action `compare_runs` (`runs`: two run ids) opens the page.

## Success Criteria *(mandatory)*

- **SC-001**: At 375x800 a finished run's result starts within the first screen.
- **SC-002**: The golden-path browser test passes.
- **SC-003**: Two results of 1,000 words are compared in well under 100 ms.
