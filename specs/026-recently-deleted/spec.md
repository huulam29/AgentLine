# Feature Specification: Recently Deleted

**Feature Branch**: `phase-96-polish`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

Deleting a pipeline kept a copy only in the pipeline history, which needs git (a Mac without developer
tools has none) and had no button to bring one back.

## Requirements

- **FR-001**: Deleting moves the pipeline's own files into Agentline's data folder. When that fails,
  nothing is deleted.
- **FR-002**: Pipelines lists what was deleted, newest first, with **Restore** and **Delete for good**.
- **FR-003**: Restore puts the files back where they were. When another pipeline has that place or
  name by now, it says so and changes nothing.
- **FR-004**: Nothing is removed for good by itself; that takes a person and a second question.
- **FR-005**: API, web and Chat; delete, restore and delete for good are audited.

## Out of scope

Deleted runs (runs are archived, never deleted), pipelines deleted before this version or in Finder.
