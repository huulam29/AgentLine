# Feature Specification: Help Inside the App

**Feature Branch**: `feature/studio-next` (phase 84)

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review.

## Context

The user guide is a Markdown file in the repository. Someone who installed the Mac app never sees
it, and nothing in the Studio says what a page is for or that shortcuts exist.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Help with the page I'm on (Priority: P1)

A `?` button in the top bar opens Help at the part about the current page.

1. **Given** the Approvals page, **When** I choose `?`, **Then** Help opens at "Approve".
2. **Given** no internet connection, **Then** Help still opens.

### User Story 2 - Find an answer (Priority: P1)

1. **Given** Help, **When** I type "monthly budget", **Then** I get the matching topics, each with the
   sentence it matched, and Enter opens the first.
2. **Given** words that match nothing, **Then** the page says so and points to the Chat.

### User Story 3 - Learn the shortcuts (Priority: P2)

1. **Given** any page and no field focused, **When** I press `?`, **Then** the list of shortcuts opens.

## Requirements *(mandatory)*

- **FR-001**: Help shows `docs/user-guide.md` of the same version as the app; no second copy.
- **FR-002**: Every page in the navigation has a help topic; a test fails when a topic goes missing.
- **FR-003**: Every keyboard shortcut a command has is in the shortcuts list; a test checks it.
- **FR-004**: Works at 375 px, in both themes, and with the keyboard alone.
