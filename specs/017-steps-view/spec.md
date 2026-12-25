# Feature Specification: A Pipeline as a List of Steps

**Feature Branch**: `feature/studio-next` (phase 85)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

The editor opens on a node graph. Most everyday pipelines are two to five steps in a line, where a
graph adds panning, zooming and handles to connect, and a new step arrives unconnected and empty.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read a pipeline (Priority: P1)

1. **Given** a simple line of steps, **When** I open it, **Then** I see a numbered list: what each
   step does, its AI tool, and its problems.
2. **Given** a pipeline that branches or loops, **Then** it opens on the graph; its Steps tab says
   where each decision goes ("Changes: back to step 1, Build (at most 2 times)").

### User Story 2 - Add, move and remove steps (Priority: P1)

1. **Given** two steps, **When** I add an AI step between them, **Then** it is connected to both
   and reads what the first one made.
2. **Given** a step that uses the one before it, **Then** it can't move above it, and the button
   says why.
3. **Given** a middle step, **When** I remove it, **Then** its neighbours are joined.

## Requirements *(mandatory)*

- **FR-001**: Both views edit the same unsaved model; saving, checks and history are unchanged.
- **FR-002**: The last view chosen is remembered in this browser.
- **FR-003**: "Add a step" shows only where the result is still one clear line at that point.
- **FR-004**: Works with the keyboard alone and at 375 px.
