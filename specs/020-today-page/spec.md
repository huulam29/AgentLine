# Feature Specification: Today

**Feature Branch**: `feature/studio-next` (phase 88)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

The app opened on the list of pipelines. Someone coming back had to look at Approvals, Problems,
Runs and Scheduled to learn whether anything needed them.

## User Scenarios & Testing *(mandatory)*

1. **Given** runs waiting for approval, **When** I open the app, **Then** the first thing I read is
   how many things need me, each with a way to act on it.
2. **Given** nothing needs me, **Then** the page says so and offers to start a run.
3. **Given** an app where nothing ever ran or is planned, **Then** I see Pipelines, where a first run
   begins.

## Requirements *(mandatory)*

- **FR-001**: The page only reads what other pages already use; no new API.
- **FR-002**: It refreshes every 5 s, at once after a decision, and not while the tab is hidden.
- **FR-003**: A run waiting for approval is listed once, not also as in progress.
