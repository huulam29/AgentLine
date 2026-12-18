# agentline for macOS

The Mac app is **Agentline Studio** in a native window. The SwiftUI shell in this folder starts
the agentline engine (a bundled Python) as a private child process and shows the web UI that
engine serves. Every screen is the web UI from `web/`: Pipelines, Runs, Approvals, Settings and
the More menu (Problems, Lessons, Insights, Costs, Logs, App reports). The shell adds only what
a browser can't do: the menu bar icon, notifications with Approve / Reject, the Dock badge,
crash capture, Finder actions and the native file dialogs. Those go through `NativeBridge`.

People who only want to use the app should read [docs/user-guide.md](../docs/user-guide.md).
This page is for building, packaging and supporting it.

## Build

You need Xcode (Swift 6, macOS 15 or later), [uv](https://docs.astral.sh/uv/) and Node (for
the web UI).

```bash
macos/scripts/build_app.sh --backend            # engine bundle + app -> macos/build/Agentline.app
macos/scripts/build_app.sh --backend --install  # ...and copy it to /Applications (~/Applications if not writable)
macos/scripts/build_app.sh                      # app only, reusing macos/build/backend
```

- `--backend` runs `macos/scripts/build_backend.sh`. It copies a relocatable Python from uv,
  installs the agentline wheel with the `server` extra into it, and copies `web/dist` (it
  rebuilds the web UI when its sources are newer). The result is in `macos/build/backend/`.
- `build_app.sh` runs `swift build -c release` and writes `Info.plist` (bundle id
  `dev.agentline.app`). It draws the icon and copies the engine bundle into
  `Contents/Resources/backend/`. Then it ad-hoc signs (`codesign --force --deep -s -`).
  With `--install` it quits a running copy first.
- **Version.** `CFBundleShortVersionString` comes from `pyproject.toml`, converted by
  `macos/scripts/app_version.sh`: `1.0.0rc1` becomes `1.0.0-rc.1`. `CFBundleVersion` is the
  git commit count. The About window shows both. The engine reports the same version in
  `GET /api/app/info` and `GET /api/status`, because it reads its installed package metadata.
  To release a new version, change `version` in `pyproject.toml`, run `uv lock`, and set the
  same version in `web/package.json` and `web/package-lock.json` (`tests/test_version.py`
  checks that they agree).

Tests: `(cd macos && swift test)`. They are XCTest and use no network and no engine. The few
Keychain tests use a throwaway Keychain service.

## Development mode

To run the app against the repository instead of the bundled engine:

```bash
uv sync --extra server && (cd web && npm ci && npm run build)
AGENTLINE_DEV_PYTHON="$PWD/.venv/bin/python" AGENTLINE_DEV_WEB="$PWD/web/dist" \
AGENTLINE_APP_SUPPORT_OVERRIDE="$(mktemp -d)" \
  macos/build/Agentline.app/Contents/MacOS/Agentline
```

`swift run` from `macos/` works too, but without notifications (they need an app bundle).

Variables for development and testing:

| Variable | Effect |
|---|---|
| `AGENTLINE_APP_SUPPORT_OVERRIDE=<dir>` | Keep all app data in `<dir>`, with pipelines in `<dir>/pipelines`. Use a scratch folder for anything that writes reports or data. |
| `AGENTLINE_DEV_PYTHON`, `AGENTLINE_DEV_WEB` | Use this Python and this built web UI instead of the bundle's. |
| `AGENTLINE_SNAPSHOT_DIR=<dir>` | Once the engine is up, save `main.png` (and more) of the app's window there. `AGENTLINE_SNAPSHOT_RUN`, `AGENTLINE_SNAPSHOT_DELAY`, `AGENTLINE_SNAPSHOT_QUIT=1` and `AGENTLINE_SNAPSHOT_SCREEN=problems` adjust it. |
| `AGENTLINE_TEST_CRASH=exception\|trap` | Crash on purpose a few seconds after launch. This works only together with `AGENTLINE_APP_SUPPORT_OVERRIDE`. |

## Where data lives

| What | Where |
|---|---|
| Data folder | `~/Library/Application Support/agentline/` (Settings > General shows it) |
| Run history (ledger) | `agentline.db` in the data folder |
| Settings | `agentline.toml` in the data folder: models, AI tools, MCP servers. It never holds keys. |
| Keys | `secrets.env` in the data folder (see below) |
| Crash and failure reports | `incidents/` in the data folder, with `running.marker` and `crash-scan.json` |
| Chat conversations, Chat files | `assistant/` in the data folder |
| Run outputs | `artifacts/` in the data folder |
| Housekeeping | `app.lock` (one app per data folder), `engine.pid`, `engine.lock`, `engine.run.json`, `.seeded` |
| Pipelines | `~/Documents/agentline/pipelines/` by default. Change it in Settings > General. On first launch an empty folder gets the `summarize-and-approve` starter pipeline. |
| App preferences | `defaults read dev.agentline.app` (the pipelines folder, and which data folders had their keys moved) |

The engine listens on `127.0.0.1` only, on a free port picked at each start. It uses a random
per-start API token (`AGENTLINE_API_TOKEN`). The app puts the token into its own window's page,
so nothing else on the Mac can use the API without it.

## How keys are stored

API keys (OpenRouter, Anthropic, OpenAI, Jira, GitHub, chat apps, MCP servers) live in one
file: `~/Library/Application Support/agentline/secrets.env`. It holds `NAME=value` lines. The
file has mode 0600 and its folder has mode 0700, so only your user can read them. The CLI's
`agentline keys set` writes the same file.

- You enter a key where the feature needs it: in Settings > Models (Add models), on an MCP
  server, under Chat apps, or in Settings > General > Other keys. The page sends it to the app,
  and the app writes it to the file. A saved key is never shown again; the page only says
  whether it is set.
- The engine reads the file at start and notices when it changes. A new key works right away,
  with no restart.
- The engine runs with `AGENTLINE_KEYS_MANAGED=file`. It never writes keys into
  `agentline.toml`.
- Keys never appear in logs or reports. Every value in the file and the API token are replaced
  with `[REDACTED]`, and so is anything that looks like a token (`sk-…`, `ghp_…`, `Bearer …`).

**Older installs (before phase 22).** Earlier versions kept keys in the login Keychain
(service `dev.agentline.keys`). On the first launch of a newer version the app copies those keys
into `secrets.env` once. It does this only for a data folder that an older version used: one
that already has `agentline.toml` or `agentline.db` and no `secrets.env`. That one Keychain read
may make macOS ask for permission. A new data folder never reads the Keychain, so a first
launch never shows that prompt. Either way the folder is marked done and never asked again.
After that you can delete the old Keychain items (see Uninstall).

## Logs

- **More > Logs** (or ⌥⌘L): the engine's output and the app's own `[app]` lines. They are kept in
  memory (the last 5000 lines) and are not written to a file. The view stays still while you
  read: scrolling up turns Follow off, and new lines show as "N new lines".
- Routine successful polling requests are not logged. Errors and changes are. To log every
  request while debugging, set `AGENTLINE_ACCESS_LOG=all`.
- Notices from the app itself start with `[app]`, for example `[app] starting engine on
  127.0.0.1:…`, `[app] engine exited (…)` or `[app] moved N key(s) from the Keychain`.

## Crash and failure reports

- **More > Problems** lists what you can fix in your pipelines (setup missing, failed runs).
  Fix this opens the Chat with the problem.
- **More > App reports** lists problems with the app itself:
  - app crashes, from macOS crash reports in `~/Library/Logs/DiagnosticReports`;
  - "agentline quit unexpectedly" (Force Quit or `kill -9`, found at the next launch);
  - engine exits the app didn't ask for, with the last log lines;
  - the engine's own exceptions and API errors.

  It has **Scan for crash reports** and **Export reports…**. The export is a `.zip` with the
  reports, their attachments, `system.txt` (app and engine version, macOS, chip),
  `engine.log` (the last 500 lines, redacted) and `summary.md`.
- Reports are files in `~/Library/Application Support/agentline/incidents/` (one `<id>.json` per
  problem, plus an `<id>/` folder for attachments). They stay on this Mac. Nothing is uploaded
  unless you connect a GitHub repository for reports in Settings > General.
- From a terminal, `agentline incidents list|show|export` and `agentline triage list|show` read
  the same folder. Set `AGENTLINE_HOME` to the data folder first.
- When the app quit unexpectedly, the next launch shows a banner with View report and posts one
  notification.

## Signing and notarization (for distribution)

No Developer ID signed or notarized build has been made yet (the project has no Apple Developer
account), so there is no `.dmg` to hand out. Until there is, people build the app themselves
(above), or use the web UI with `agentline serve`; see the
[user guide](../docs/user-guide.md#1-install), which also explains opening an unsigned copy
someone else built (right-click > Open, or System Settings > Privacy & Security > Open Anyway).

`build_app.sh` makes an ad-hoc signed app, which is fine on the Mac that built it. To give the
app to other people, sign it with a Developer ID and have Apple notarize it, so Gatekeeper opens
it without warnings:

```bash
export AGENTLINE_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
export AGENTLINE_NOTARY_PROFILE=agentline-notary
macos/scripts/build_app.sh --backend
macos/scripts/sign_and_notarize.sh --dry-run    # print every step and change nothing
macos/scripts/sign_and_notarize.sh              # -> macos/build/Agentline-<version>.zip
macos/scripts/sign_and_notarize.sh --dmg        # -> macos/build/Agentline-<version>.dmg instead
```

One-time setup:

1. Get a **Developer ID Application** certificate from your Apple Developer account and add it
   to your login keychain. `security find-identity -v -p codesigning` lists the identities.
2. Store notary credentials as a keychain profile. The app-specific password stays in your
   keychain:
   `xcrun notarytool store-credentials agentline-notary --apple-id you@example.com --team-id TEAMID`

The script refuses to run unless both environment variables are set. No identity, Apple ID or
password is ever kept in the repository. It works on `macos/build/Agentline.app`, or on another
bundle passed with `--app PATH`. These are the steps:

1. **Sign the nested code, inside out.** It signs every Mach-O file in the bundle (the bundled
   Python, `libpython`, every extension module `.so` and dylib), deepest path first. Each file
   gets the hardened runtime (`--options runtime`) and a secure timestamp. Executables also get
   `macos/Agentline.entitlements`. `--list` prints that order.
2. **Sign the app** the same way, without `--deep`, then run
   `codesign --verify --deep --strict`.
3. **Archive.** It makes a zip with `ditto -c -k --keepParent`, or with `--dmg` a signed `.dmg`
   with `hdiutil`.
4. **Notarize.** It runs `xcrun notarytool submit --keychain-profile … --wait` and stops if the
   result isn't `Accepted`. Run the printed `notarytool log` command to see why.
5. **Staple** the ticket to the app (and the dmg). For a zip it makes the archive again from
   the stapled app.
6. **Verify** with `codesign --verify --deep --strict`, `spctl -a -vv -t exec`,
   `stapler validate`, and for a dmg `spctl -a -t open --context context:primary-signature`.

**Entitlements** (`macos/Agentline.entitlements`) are kept to one:
`com.apple.security.cs.allow-unsigned-executable-memory`. Python's `ctypes` and `cffi` build
libffi callback trampolines in memory that is written and then executed. Under the hardened
runtime that crashes without this entitlement. Library validation stays on: every library in the
bundle is signed with the same Team ID. The app's own executable gets no entitlements.

`tests/test_sign_script.py` checks the refusal without settings, the inside-out order and both
dry runs on a fake bundle. Real notarization needs an Apple Developer account and was not run
in CI.

## Uninstall

```bash
osascript -e 'tell application id "dev.agentline.app" to quit'
rm -rf /Applications/Agentline.app ~/Applications/Agentline.app
rm -rf ~/Library/Application\ Support/agentline     # run history, settings, keys, reports
defaults delete dev.agentline.app
```

Your pipelines in `~/Documents/agentline/pipelines` (or the folder you picked) are left alone.
Delete them yourself if you don't want them.

If you used a version from before phase 22, old keys may still be in the login Keychain. Open
Keychain Access and search for `dev.agentline.keys`, or delete them one at a time:
`security delete-generic-password -s dev.agentline.keys -a OPENROUTER_API_KEY`.
