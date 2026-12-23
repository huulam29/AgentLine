# Feature Specification: Everyday Actions

**Feature Branch**: `feature/studio-next` (phase 87)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

A pipeline could comment on Jira, open a pull request or run a shell command, but someone who isn't
a developer had no way to read a web page, keep a result as a file or send an email without a
script. An action's options were names and values to type.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read, write, save (Priority: P1)

1. **Given** a page's address in the run's input, **When** the run starts, **Then** the next step
   gets the page's text.
2. **When** a run ends with Save a file, **Then** a readable document is in the folder I chose, and
   a file that was already there is untouched unless I asked for that.

### User Story 2 - Send an email (Priority: P1)

1. **Given** no mail account, **Then** the pipeline needs setup, and the form asks only for what's
   missing and can test it without sending anything.
2. **Given** a crash while an email was being sent, **Then** a person decides whether to send again.

### User Story 3 - Fill in a form (Priority: P1)

1. **When** I pick an action, **Then** its options are labelled fields, and the main one already
   holds what the step before made.

## Requirements *(mandatory)*

- **FR-001**: `web.read` never opens this computer or its network, also through a redirect or a name
  that resolves there, unless `allow_local: true` is written in the pipeline.
- **FR-002**: `file.save` can't leave its folder through a file name, write into agentline's own
  data (except `files/`), write a runnable file type, or take its folder from a run's values.
- **FR-003**: A `.csv` never holds a cell a spreadsheet would run as a formula.
- **FR-004**: The mail password is never in the ledger, logs, results or errors; the connection is
  encrypted except to this computer.
- **FR-005**: A failure before the email is handed over is an ordinary retry; an unknown outcome is
  `on_unknown` (default `halt`).
- **FR-006**: Actions without a form (a plugin's) keep names and values.
