# Phase 131: teach a step from your correction

Approach: Spec Kit (specs/036-teach-a-step), Lane 1.

Under a result that a person edited before approving, **Teach this step** compares the AI's version with the person's
and suggests one rule. The person reads it, changes it, and adds it to the step's own instructions, under one heading.
`teach.py`, `api/teach.py`, `TeachStep.tsx`, Chat `teach_step`.

- Two calls on purpose. A result can hold text from a web page or a letter, and a rule counts for every later run, so
  no rule is ever added without a person reading it. Both versions are marked as data in the prompt.
- A correction of a fact or a name gives no rule, and the box says so.
- The rule goes into the pipeline file through `roundtrip.apply_model` (comments stay) or into the text file that the
  step names, with a history entry, so it can be taken back like any other edit.
- Not tried with a real model: how good the suggested rules are.
