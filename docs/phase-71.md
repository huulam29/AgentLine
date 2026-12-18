# Phase 71: Fix buttons for "Needs setup", restore in the GUI, honest install docs

Approach: Direct (user asked to proceed without approval; review findings act as the spec)

The rc.1 peer review (plan item 6, journey 5 and gate "Docs match the product") found that
"Needs setup" listed correct sentences but no way to act on them, that restore needed a long
Terminal command, and that the user guide promised a DMG that doesn't exist.

## 1. A Fix button for every setup item

- `preflight.py`: every `SetupIssue` carries `action`, a machine-readable fix (the module
  docstring lists the kinds): `secret` (fields with plain labels, placeholder, help, link;
  `test: jira|github`), `ai_tool`, `sign_in` (`claude auth login`), `install`, `settings`
  (tab), `editor` (node), `check`. `FIELDS` holds the labels; `field(name)` falls back to a
  generic "Key" label. Messages no longer name variables (`JIRA_BASE_URL` and friends only in the
  form's secondary text and in `detail`); "Settings → Harnesses" in preflight is now
  "Settings → AI tools".
- `connections.py` + `POST /api/connections/{jira|github}/test {values}`: a connection test with
  typed values overlaid on the saved ones, for this test only (never saved or logged).
- Web: `components/Preflight.tsx` shows a Fix button per item that opens its steps in place;
  `SecretForm` saves through `PUT /api/secrets/{name}` (secrets file only), checks values first
  (`lib/setupFix.ts`), offers Test connection, then checks again (`GET
  /pipelines/{file}/preflight` in the editor, `start-info` in Start a run) and shows **Ready**.
  `ai_tool` opens the existing Add an AI tool dialog on that preset. `#/settings?tab=<tab>` opens
  a Settings tab. The editor's badge turns into "Ready" once fixed.
- Chat parity: `setup_fix {pipeline, name, value?}`. LIVE STATE lists each pipeline's fillable
  names; `_check_one` accepts only names the pipeline still needs and drops any value for a
  secret (typed on the card). The web saves it and reports what is left.

## 2. Restore in the GUI

- `backup.stage()` checks the zip (`check_zip`: manifest, `_safe_members`, CRC, has `home/`)
  and keeps it as `<home>/restore-pending/backup.zip`. `apply_pending()` runs first in
  `agentline serve`, before the ledger opens: it waits up to 15 s for the old engine's lock
  (if still held it keeps the zip and returns), restores with the existing `restore()`, which
  keeps the old folder as `<home>.before-restore-<time>`, drops the staged copy from that safety
  copy and writes `<home>/restore-result.json`. A failure drops the staged zip (no retry loop)
  and records the error; `restore()` already puts the old folder back.
- API (`api/app.py`): `POST /api/app/restore` (raw zip body, local requests only, behind the
  token like every `/api` route, 8 GiB cap) stages and restarts `serve` in place (`restart:
  "restarting"`); in the Mac app it answers `restart: "app"` and the web asks the native bridge
  to restart; the dev server answers `"manual"`. `GET /api/app/restore` gives `{pending, last}`,
  `DELETE /api/app/restore` drops a staged backup, `DELETE /api/app/restore/result` forgets the
  result. Upload errors are plain and don't show temp paths.
- Web: `components/RestoreBackup.tsx` ("Restore from backup…" next to Back up now, a confirm
  dialog that says what is replaced and that a safety copy is kept, then waits for the engine to
  come back and reloads) and `RestoreBanner` (App top: success, failure, or a staged backup
  waiting for a restart, with "Don't restore").
- Chat parity: `restore_backup` (card takes the file, own click; details say what is replaced).
- `paths.py`: `RESTORE_PENDING`, `RESTORE_RESULT` in `LAYOUT`; backups skip both.

## 3. Docs

`docs/user-guide.md` §1 (no DMG yet: build with `macos/scripts/build_app.sh --backend
--install`, opening an unsigned copy from someone else, or a browser with `agentline serve`),
§6 (the Fix buttons), §11 (restore from Settings); README top; `macos/README.md` signing section;
CHANGELOG (Unreleased, including a correction of the rc.1 signed-build line).

## Checked

- pytest: `tests/test_preflight.py`, `tests/test_backup.py` (stage + startup apply, serve applies
  before the ledger, malicious zips refused with nothing staged, a failed swap leaves every file
  as it was, a held engine lock keeps the zip, API local-only), `tests/api/test_connections.py`
  (fake Jira/GitHub servers), `tests/ai/test_assistant_parity.py`.
- vitest: `lib/setupFix.test.ts`, `components/RestoreBackup.test.ts`, `assistantApply.test.ts`.
- In the built-in browser on a scratch data folder (`agentline serve` on :8793, fake Jira
  values): the ticket pipeline's Connect Jira form flagged an address without https, saved the
  three values to the scratch `secrets.env` only, and showed Ready; the coder pipeline showed
  Install Codex with the command and Check again. Restore: a backup taken in the page, a
  pipeline deleted, Restore from backup → the dialog → restart → page reloaded with the banner,
  the pipeline back, keys kept, the old folder kept as `p71-home.before-restore-…`; a file that
  isn't a zip was refused with a plain message.

## Not done / limits

- Test connection was not run against a real Jira or GitHub (fakes only); the browser check
  didn't press Test, to avoid sending fake credentials to a real site.
- The Mac app path (`restart: "app"`) wasn't tried in the app: the app holds `app.lock` and
  writes `engine.log` inside the data folder, which move with the safety copy; the guide asks
  to reopen the app after a restore if anything looks stale.
- There is no setting kept in `agentline.toml` among the current setup items (Jira values are
  read from the environment / secrets file by `JiraClient.from_env`), so no `setting` fix kind
  was added.
