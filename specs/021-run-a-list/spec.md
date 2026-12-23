# Feature Specification: Run a List

**Feature Branch**: `phase-89-batch-runs`

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review

**Input**: "Start one pipeline once per row of a list, for someone who has 30 customer messages or
a spreadsheet of products."

## Triage

Lane 2, score 4/5 (Q2 no). Q1 yes: ledger schema, `LedgerTx`, HTTP API, a Chat action. Q3 yes:
engine, API, web, CLI, Chat. Q4 yes: submits runs and migrates the ledger. Q5 yes. Overrides:
ledger schema change, Q1 and Q4 both yes.

## User Scenarios & Testing

### User Story 1 - Start a list (P1)

Someone with 30 customer messages opens Start a run, chooses **Run a list**, pastes the messages or
drops a CSV or Excel file, checks which column answers which question, gives one shared answer for
the rest, sees the first rows, the number of runs and what is wrong with which row, and starts.

1. **Given** a pipeline with one question and a pasted column, **then** no matching is asked for.
2. **Given** columns named like the questions, **then** they are matched already.
3. **Given** a row without a required answer or with a word where a number belongs, **then** it is
   named in plain words, and the list starts only without it, when the person says so.
4. **Given** a pipeline that needs setup, a used-up monthly budget or too many rows, **then**
   nothing starts and the reason is a sentence with what to do.
5. **Given** a double click, a retried request or two tabs, **then** there is one list.

### User Story 2 - Watch it, pause it, go through it (P1)

The list's page says "12 of 30 done, 2 need you, 1 failed" and shows a row per run with its result.
The person pauses, resumes or stops it, retries the failed ones, and goes from one answer that waits
for approval to the next.

1. **Given** "3 at a time", **then** never more than 3 of its runs are being worked on by this list.
2. **Given** a kill at any point, **then** after a restart it goes on, and no row has two runs.
3. **Given** the monthly budget is used up or the pipeline lost its setup, **then** the list pauses
   itself and says why. Five failures in a row pause it too.

### User Story 3 - Take the results away (P2)

**Save as a spreadsheet** gives a CSV with the input columns, the status and every result field,
which opens in Excel and never runs a formula that came from a row or an AI answer.

### Edge Cases

- A message with line breaks: Excel's quoted cells, and an empty line between messages.
- No header row, duplicate or empty column names, empty rows, rows of different length.
- The pipeline is changed or deleted while a list is going.
- A hostile file: a zip bomb, a huge cell, an unclosed quote, formulas.
- 200 rows must not bury everything else in Runs, Today, Approvals and notifications.

## Requirements

- **FR-001**: A list and its rows are stored in the ledger (migration 4, both backends).
- **FR-002**: A row's run is created in the same transaction that marks the row started, with the
  dedupe key `list:<list>:<row>`; a list has a request key, so a repeated Start returns the first.
- **FR-003**: A loop in `serve` tops up each list to its "at a time" number from the ledger only.
  Runs that wait for a person don't count.
- **FR-004**: Start, resume and every top-up check the pipeline's setup and the monthly budget.
- **FR-005**: Rows are read, matched and checked by the server only; the web, the CLI and the Chat
  use the same check.
- **FR-006**: At most 200 rows (`[lists] max_rows`), 1 to 10 at a time (default 3).
- **FR-007**: The cost estimate is the average of this pipeline's last finished runs that cost
  something, from 3 runs on, and says so. With less there is none.
- **FR-008**: Each run has an audit row naming who started (or retried) it.
- **FR-009**: The Runs list, Today, Approvals and notifications show a list as one entry.
- **FR-010**: No bulk approve. Approving goes from one result to the next.
- **FR-011**: Chat actions and `agentline lists` do what the page does.
- **FR-012**: Input is redacted before it is stored; the CSV is formula-safe.

## Success Criteria

- **SC-001**: Killing the loop between any two rows and starting it again gives exactly one run per row.
- **SC-002**: A list of 200 rows adds one line to the Runs list, not 200.
