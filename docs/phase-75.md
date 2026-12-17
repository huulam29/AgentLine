# Phase 75: each.<input>, the Team template, repository setup check

Approach: Spec Kit (specs/012-team-rework; user approved "build all" after phase 74 built gap B)

Gap C of the spike-log comparison (`docs/phase-74.md`): a `for_each` QA task couldn't read its own
developer's result, so its prompt could only be generic. Claude Code's manager had written each
QA reviewer a brief with the developer's claims and the task's risks, and that caught a bug
agentline's QA missed.

## `{{each.<input>}}`

- In a `for_each` node's prompt and `with:` templates, `each.<input>` is the entry of list input
  `<input>` at this task's position (`compile._each`; an artifact reference is read from its
  file). Missing when the input isn't a list or is shorter.
- Validation (`validate.py`, `template.each_references`): `each.x` must name a declared input;
  `each` outside a `for_each` node is reported.
- The Chat's node guide mentions it.

## Team template (`templates/team/`)

plan (manager: brief, acceptance, `qa_checks` per task) → build (`for_each`, 2 at a time,
`rerun: review.changes`) → qa (`for_each`, 1 at a time, `rerun`, reads `{{item}}` with its QA
checks and `{{each.build}}` with the developer's `claims`) → gather (`shell.run`, verdicts and
`changes` by task id) → check → loop (max 2, then needs-review) or finished (`summary.py`: the
branches). Text input; local workspaces; nothing pushed. Gallery: "Needs Claude Code".

## Repository setup check

Every workspace checks out a repository configured in agentline.toml (`select_repo`), so a
pipeline with a workspace step and no `[repos.*]` always failed after it started. `preflight`
now reports it (`kind: repository`, first such step). There is no GUI for repositories yet; the
fix text says what to add to agentline.toml.

## Tests

`tests/pipeline/test_rerun.py` (each renders the task's own entry; validation),
`tests/pipeline/test_dryrun.py` (Team dry run: one rework round, then finished),
`tests/test_preflight.py` (repository check), template lists in
`tests/cli/test_templates_schedules.py` and `tests/test_clean_install.py`.

Not run against a real model: the Team template's prompts were adapted from the spike-log
experiment's, which did run, but this template itself has only been dry-run.
