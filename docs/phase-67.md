# Phase 67: 1.0 release candidate docs and Mac packaging

Approach: Direct (user asked to proceed without approval)

Branch `phase-67`, on `main` after phases 60-66 (main merged in twice: the styles.css fix and
phase 65).

## What changed

1. **No Keychain prompt on a new data folder.** The one-time `KeyMigration` (phase 22) read the
   login Keychain (`dev.agentline.keys`) on the first launch of every data folder. Builds are
   ad-hoc signed, so macOS asked for access. Now `KeyMigration.shouldRun(home:alreadyDone:)`
   allows the read only for a folder that an older app used: `agentline.toml` or `agentline.db`
   already there before the engine starts, and no `secrets.env`. The per-folder flag
   (`keysMovedToSecretsFile:<home>` in the app's defaults) is set whatever the answer, so a
   folder that started fresh is never migrated on a later launch (when it has a ledger). Tests
   in `SecretsFileTests`: a missing folder, a folder with only `running.marker`/`app.lock`, a
   later launch, an old install (toml or db) once, a folder with a secrets file. The engine's
   `agentline.toml` header comment now says keys live in `secrets.env`.
2. **`macos/README.md`** rewritten for 1.0. It covers the app as Studio plus a native shell,
   build and version, development variables, the data folder table, keys in `secrets.env` (and
   the old Keychain migration), Logs, Problems / App reports / export, signing and
   notarization, and uninstall.
3. **Signing and notarization.** `macos/scripts/sign_and_notarize.sh` and
   `macos/Agentline.entitlements` (one entitlement, `allow-unsigned-executable-memory`, for
   libffi callbacks in ctypes/cffi; library validation stays on). The script reads
   `AGENTLINE_SIGN_IDENTITY` and `AGENTLINE_NOTARY_PROFILE` (exit 2 without them). It signs
   every Mach-O file inside out (deepest first; executables with the entitlements), then the
   app (no `--deep`). Then it makes a zip or `--dmg`, runs `notarytool submit --wait` (stops
   unless Accepted), staples, and runs `codesign --verify --deep --strict`, `spctl` and
   `stapler validate`. `--dry-run` prints the steps; `--list` prints the signing order. On the
   real build it finds 17 files (python3.11, libpython, 6 site-packages modules, lib-dynload,
   Tcl/Tk dylibs). `tests/test_sign_script.py` (macOS only) checks it on a fake bundle with real
   Mach-O files.
4. **Version 1.0.0rc1.** Set in `pyproject.toml` (`uv.lock` updated), `1.0.0-rc.1` in
   `web/package.json` and its lock. `agentline.__version__` now reads the installed package
   metadata, not a literal, so `/api/app/info`, `/api/status`, reports and bundles follow
   `pyproject.toml`. `build_app.sh` takes `CFBundleShortVersionString` from
   `macos/scripts/app_version.sh` (PEP 440 to semver) and `CFBundleVersion` from the git commit
   count. The app's About is the standard panel, so it shows "1.0.0-rc.1 (N)".
   `tests/test_version.py` checks that the engine, the web package and the Mac version agree,
   and `test_app_info` checks the API's version.
5. **`docs/user-guide.md`** for people who use the app: install, connect an AI provider,
   starter pipeline, approve, result, Needs setup, more pipelines and the Chat, the More pages,
   costs and the background AI budget (phase 65), help and report export, your data. The labels
   are taken from `web/src`. The root `README.md` now opens with what agentline is and a Get
   started section; the developer sections follow under "For developers".
6. **`CHANGELOG.md`** (Keep a Changelog) with `[1.0.0-rc.1]`: user-visible changes of phases
   60-66.

## Files outside the listed scope

- `src/agentline/__init__.py`: `__version__` from package metadata (the version in
  `/api/app/info` was a hard-coded literal there).
- `tests/test_version.py`, `tests/test_sign_script.py`, one assertion in
  `tests/api/test_app_routes.py`.

## Not done

- Real signing and notarization were not run (no Developer ID here); only the dry run and the
  file order were tested.
- The migration change was checked by unit tests and `swift build`. The app was not launched
  on a fresh data folder to watch for the prompt by hand.
- The Settings > General version line (engine version) is unchanged; Settings > General was
  owned by phase 65.
