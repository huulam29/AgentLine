# Phase 68: one place for the data folder, and backup / restore

Approach: Direct (user asked to proceed without approval)

Architecture finding A5 from the release review: about 25 modules worked out the data folder
from `AGENTLINE_HOME` on their own, and nothing listed what the folder holds or backed it up.

## What changed

### `src/agentline/paths.py`
- `home()` is the one rule: `$AGENTLINE_HOME` with `~` expanded, else `~/.agentline`. An empty
  value means the default, as before. It reads the environment on every call (never at import),
  so the per-test `AGENTLINE_HOME` from `tests/conftest.py` and the Mac app's restart are seen.
- Named constants and functions for everything in the folder: `ledger_file`, `secrets_file`,
  `people_file`, `setup_file`, `budget_file`, `chat_instructions_file`, `chatlink_file(platform)`,
  `engine_lock_file`, `run_marker_file`, `feedback_pending_file`, `telemetry_state_file`,
  `jira_poll_state_file`, `harness_migration_marker`, and the folders `assistant_dir`,
  `conversations_dir`, `attachments_dir`, `transcripts_dir`, `artifacts_dir`, `incidents_dir`,
  `issues_dir`, `triage_dir`, `reviews_dir`, `skills_dir`, `state_dir`, `mirrors_dir`,
  `worktrees_dir`, `probes_dir`. `LAYOUT` lists each entry with a description and whether a
  backup takes it; the module docstring is the readable map of the folder.
- Every module that read `AGENTLINE_HOME` now calls `paths` (issues, harness_migration, vision,
  skills, feedback, assistant, telemetry, triage, people, artifacts, costs, incidents,
  chat_instructions, review, setup, secrets, conversations, cli/env, chatlink/state,
  workspaces/git, sources/jira_poll, api/app, probe, serve's engine lock). The old helper
  functions (`agentline_home()`, `chatlink.state.home()`, `secrets_path()`...) stay as thin
  wrappers, so callers and tests that patch them keep working.
- No file moves or renames: every path is the same as before
  (`tests/test_paths.py::test_existing_locations_unchanged`).
- One small unification: modules that didn't expand `~` in `AGENTLINE_HOME` (most of them) now
  do, like `cli/env`, `artifacts`, `people` and `api/app` already did. Before, a literal
  `AGENTLINE_HOME=~/x` sent those modules to a relative `./~/x` folder.
- The Mac app's `AGENTLINE_APP_SUPPORT_OVERRIDE` is read only by the app (it sets
  `AGENTLINE_HOME`, `AGENTLINE_DB` and `AGENTLINE_CONFIG` for the engine); the engine never read
  it and still doesn't.
- `tests/test_paths.py::test_only_paths_reads_agentline_home` parses every module under
  `src/agentline` and fails on any use of the string `"AGENTLINE_HOME"` outside `paths.py`
  (docstrings and help text that mention `$AGENTLINE_HOME/...` are fine).

### Backup and restore (`src/agentline/backup.py`)
- `agentline backup [--to FILE.zip] [--include-secrets] [--json]` (default
  `./agentline-backup-<time>.zip`) and `POST /api/app/backup` (local requests only, like
  `/api/app/reveal`; a download, built in a temp folder that is removed after the response).
- The zip: `manifest.json`, the data folder under `home/`, and parts that live outside it under
  `external/` (a SQLite ledger elsewhere via `$AGENTLINE_DB`, an `agentline.toml` outside, the
  pipelines folder with its lessons and history, e.g. the Mac app's
  `~/Documents/agentline/pipelines`).
- The SQLite ledger is copied with the sqlite backup API from its own connection, so it is
  consistent while the engine writes. The live `-wal`/`-shm` files are not copied. A Postgres
  ledger is not in the zip; the manifest, the CLI and the API (`X-Agentline-Notes`) say to use
  `pg_dump`.
- Left out: `secrets.env` (unless `--include-secrets`; the API never includes it), git mirrors,
  run worktrees, probe clones, `engine.lock`, `engine.run.json`, `app.lock`, symlinks. A
  destination inside the data folder is refused.
- `agentline restore FILE.zip [--json]`: reads the manifest (format 1), refuses unsafe entry
  paths, takes the engine lock to check that no engine runs on the folder (refuses with the
  holder's address otherwise), extracts into `<home>.restoring-<time>`, moves the current folder
  to `<home>.before-restore-<time>` and renames the new one into place. When the backup has no
  `secrets.env`, the current one is carried over (0600). `external/` parts are put in
  `<home>/restored-external/` and listed with their original paths; nothing outside the data
  folder is overwritten.

### Web and Chat
- `web/src/components/BackupNow.tsx`: Settings > General > Backup, "Back up now" calls the API
  and saves the zip with `saveBlob` (a download, or the Mac app's Save panel). Mounted with one
  line in `GeneralSection`.
- Chat action `backup` (no fields): `ACTION_TYPES`, `_check_one`, GUIDE and `title` in
  `assistant.py`; type, `actionTitle`, `OWN_CLICK` (a download gets its own click), deps
  `backup` and `applyAction` in `web/src/lib/assistant.ts`; row in `docs/phase-25.md`.
- CHANGELOG (1.0.0-rc.1 > Added) and the user guide (§11 Back up and restore) have entries.

## Tests
- `tests/test_paths.py`: the single-reader check, call-time env reads, default and `~`, every
  module's existing location.
- `tests/test_backup.py`: backup while a ledger connection is open (the copied DB has the row),
  secrets excluded by default and included only with `--include-secrets`, outside parts under
  `external/`, Postgres note, refusing a destination inside the folder, restore (replaces the
  folder, keeps the old one, carries keys over, 0600), restore refused while the engine lock is
  held, unsafe zip paths refused, API local only and never with secrets.
- `web/src/lib/assistantApply.test.ts`: the `backup` action calls the backup dep and titles it.

## Not done
- No restore from the GUI (the engine would have to stop itself first); the CLI does it.
- Restoring on Windows while another program has a file open in the data folder fails at the
  rename, and the current folder is left as it was.
