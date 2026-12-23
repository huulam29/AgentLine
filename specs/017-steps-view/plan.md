# Implementation Plan: A Pipeline as a List of Steps

**Spec**: [spec.md](spec.md)

Web only. `lib/steps.ts` turns the editor's `Model` into numbered steps (order from
`lib/layout.ts`) and has the edits as pure functions; `components/StepsView.tsx` shows them next to
the existing inspector. The pipeline file format, API and engine don't change.

**Constitution check**: pipelines stay plain YAML, saved through the same comment-preserving path.
Chat parity: adding, moving and removing steps are pipeline edits the Chat already makes.
