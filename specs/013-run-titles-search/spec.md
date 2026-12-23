# Feature Specification: Find, Name and Tidy Up Runs

**Feature Branch**: `phase-81-run-titles`

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review

**Input**: The Runs list shows every row as "Summarize and approve #…" over a hash. Nobody can
find "the summary about the travel budget": no search, no naming, no way to tidy up.

```text
Lane: 2
Score: 4/5
- Q1 Boundary: YES - LedgerTx and the schema (SQLite + Postgres), the runs API, a Chat action
- Q2 Ambiguity: NO - the task answers the open points; the rest is decided in plan.md
- Q3 Duration: YES - over 8 files and 400 lines
- Q4 Blast radius: YES - ledger migration; redaction of the stored text
- Q5 Review cost: YES
Overrides applied: 4 (ledger schema change: at least Lane 2)
Escalation triggers to watch: none above Lane 2
```

## User Scenarios & Testing

### User Story 1 - I recognise a run by what it is about (P1)

The list's first line is a title: the name I gave the run, else a title from its result, else
the start of what I put in. The second line says which pipeline, its number and when.

1. **Given** a finished run whose result has `title: "Travel over plan"`, **Then** the row, the run
   header, its approval card and the pipeline's "last run" say "Travel over plan".
2. **Given** a run that has just started, **Then** its title comes from its input.
3. **Given** a run with neither, **Then** the pipeline and number are the title ("Weekly #4").
4. **Given** any run, **Then** its id is only in the run's details, with a Copy button.

### User Story 2 - I search and filter (P1)

1. **Given** 5,000 runs, **When** I type "travel budget", **Then** I see the runs with both words in
   their title, pipeline name, input or result, wherever they are in the history.
2. **Given** nothing matches, **Then** a plain sentence says so with a Clear button.
3. **Given** more runs than fit, **Then** "Show more" adds the next ones; the numbers (#23) are right.
4. `/` puts the cursor in the search box.

### User Story 3 - I tidy up (P2)

1. I rename a run in place; an empty name goes back to the automatic title.
2. A pinned run stays in a group on top.
3. An archived run leaves the list and is found under "Archived"; it still counts in Costs and
   Insights. I can select several and archive them together.
4. **Given** a run that is still going or waits for a person, **Then** it can't be archived.

### Edge Cases

- An archived run that is retried comes back to the list by itself (new activity after archiving).
- Accents and case don't matter in a search ("cafe" finds "Café").
- A database with thousands of old runs opens at once; titles and search text fill in, newest
  first, and the list says so while older runs aren't searchable yet.
- A secret in an input or result is redacted before the title and search text are stored.

## Requirements

- **FR-001**: Title = person's name, else a title-like field of the result, else the input's title,
  ticket key or first line, shortened to 80 characters.
- **FR-002**: Search runs on the server over title, pipeline name, `#number`, input text and result
  text; every word must match. Status, pipeline and archived filters combine with it.
- **FR-003**: Lists page with a cursor; run numbers are computed on the server.
- **FR-004**: Rename, pin and archive never change `runs.updated_at` or any run state; each writes an
  audit row naming who did it.
- **FR-005**: Stored titles and search text are redacted, before being cut.
- **FR-006**: Filling old runs is incremental and bounded; no list request reads artifacts.
- **FR-007**: Chat actions and CLI commands do the same things.
- **FR-008**: Existing endpoints and `agentline runs list` keep working as they did.

## Success Criteria

- **SC-001**: With 5,000 runs, the first page and a search each answer faster than the old list did.
- **SC-002**: The Runs page and the Pipelines home download at least 10 times less per poll.
- **SC-003**: The ledger contract tests cover every new operation.
