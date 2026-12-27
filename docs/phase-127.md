# Phase 127: about you and your work

Approach: Spec Kit (specs/033-about-you), Lane 1.

One text in Settings > General (`<home>/about-you.md`) that every AI step reads after its own instructions, and the Chat
too. Ask for changes can add a line to it. `aboutyou.py`, `api/aboutyou.py`, `AboutYou.tsx`.

The order in a step's instructions: its own text, the run's input, About you, then what a person asked to change. Later
text and the sentence in the section both say that the step's own instructions win. How well a real model keeps to that
isn't tried; the tests use an AI that repeats what it was told.
