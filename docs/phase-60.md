# Phase 60: test the real product, a starter template that works on a clean install

Approach: Direct (user asked to proceed without approval).

A hands-on review of a fresh Mac install found the seeded `ticket-to-eod` pipeline invalid out of
the box: its agent nodes name `harness: claude-code`, and since phase 44 only `builtin` is built
in. The suite missed it because `tests/conftest.py` put the old built-ins (and the old
claude-code fallback) back for every test.

## What changed

- **Tests see the real product.** `tests/conftest.py` no longer patches anything by default: only
  `builtin` is built in, and a node (or the Chat) with no harness gets `builtin`. A test that
  needs the CLI harnesses opts in with `@pytest.mark.cli_harnesses`: the presets (claude-code,
  codex, aider, opencode, hermes-agent) are set up, as an install that added them, and "Chat uses"
  is claude-code unless the test saves its own choice (`cli_harnesses(chat=False)`: no Chat
  choice). The old fallback is never brought back: test pipelines that run on a fake claude-code
  runner now say so (`defaults: { harness: claude-code }` in test_review, test_triage,
  test_chatlink's helpdesk). The `builtin_only` marker is gone (it is the default now).
- **New template `summarize-and-approve`** (`src/agentline/templates/summarize-and-approve/`):
  text start input (`start: { input: text }`), one agent step with no `harness:` (the pipeline
  default, i.e. `builtin` with its default model), and a gate that shows the title and summary.
  `agentline templates` lists it.
- **Starter template.** `templates.STARTER_TEMPLATE = "summarize-and-approve"`. The Mac app seeds
  it on first run (`LaunchSpec.seedTemplate` in `BackendLaunch.swift`, log line in
  `BackendManager.swift`), and so does Settings > General when it picks an empty pipelines folder
  (`PUT /api/app/pipelines-dir`, which also seeded `ticket-to-eod`). `ticket-to-eod` stays a
  template.
- **Templates.**
  - `pr-review`: the review step only reads the diff it is given, so it no longer names
    `claude-code` (nor `allowed_tools` / `max_turns`, which the builtin harness doesn't use).
    It validates on a clean install.
  - `ticket-to-eod`, `feature-factory`: their agents read and edit a repository, so they keep
    `harness: claude-code`. Their description ends with "(needs Claude Code)" and a header comment
    says where to add it.
  - `helpdesk`, `nightly-tests` already validated.
- **Plainer harness error.** A preset that isn't set up now reads: "harness 'claude-code' isn't
  set up: add it under Settings > Harnesses (it runs the 'claude' program, which must be installed
  on this computer), or pick a harness you have set up for this step". The validator no longer adds
  its generic "pick from Settings → Harnesses / Models" hint when the message already names
  Settings.
- **New tests.** `tests/test_clean_install.py`: an empty `$AGENTLINE_HOME` and no agentline.toml
  has only `builtin`; the starter validates and dry-runs; `agentline new <starter>` into an empty
  folder validates and leaves the file untouched; every packaged template validates or fails only
  with the harness message above; the Swift seed constant matches `STARTER_TEMPLATE`.
  `tests/test_layering.py`: `app`, `scheduler`, `worker`, `context`, `graph`, `states` import no
  product feature (`api`, `assistant`, `triage`, `review`, `chatlink`, `runchat`, `issues`,
  `costs`, `live`, `setup`, `agents`, `config`, `incidents`), checked with `ast` over every import
  form (function-level, `TYPE_CHECKING`, relative). One allowed pair: `worker` → `incidents`
  (`is_bug`); a test fails if it is no longer needed.

## Product bug found by the new tests

- **The phase 44 harness migration pinned new pipelines to claude-code.** It runs once per data
  folder on the first command that loads the config. On a new install that first command is often
  `agentline new <template> pipelines` (it validates what it wrote): the migration then saw the
  just-written starter's agent node with no harness, took it for an old pipeline that relied on the
  claude-code fallback, and added `defaults: { harness: claude-code }`, making it invalid again.
  Fix: `harness_migration.fresh_install()`: a data folder with no ledger (`agentline.db`), no
  `setup.json` and no `$AGENTLINE_DB` is only marked done. Tests: `test_a_new_install_is_not_
  migrated`, `test_an_install_with_a_ledger_is_migrated`, and the clean-install `new` test.

## Decisions

- `cli_harnesses` restores the presets but not the old claude-code fallback: a test whose nodes
  should run on claude-code has to say so in the pipeline, like a user would.
- `ticket-to-eod` and `feature-factory` keep naming claude-code instead of silently running their
  coding steps on `builtin` (which has no tools on pipeline nodes and would validate but do
  nothing useful). Moving harness checks to run start is a separate phase.
- `examples/` are unchanged: they are developer fixtures for the demo and e2e harnesses, which set
  their harnesses up themselves.

## Known limits

- The web text in Settings > General (`web/src/components/SettingsExtra.tsx`) still says "An empty
  folder gets the ticket-to-eod template" (web/** was out of scope for this phase).
- An install that predates phase 44, never ran the engine against its home folder's ledger, has no
  `setup.json` and uses no `$AGENTLINE_DB` is now treated as new and is not migrated.
- The starter template was dry-run only; it has not been run against a real model here.
