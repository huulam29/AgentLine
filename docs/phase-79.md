# Phase 79: release 1.0.0 (not signed)

Approach: Direct (Lane 0: release packaging and docs).

- The user merged the release candidate into `main` (PR #11) and chose to release 1.0.0 without
  an Apple signature.
- Release assets: `Agentline-1.0.0-mac.zip` (the Mac app with its engine, ad-hoc signed, arm64,
  macOS 15+), `agentline-1.0.0-py3-none-any.whl` (carries the web UI) and the sdist.
- The user guide installs from the release page: download the app and allow it once in
  System Settings > Privacy & Security > Open Anyway (right-click > Open no longer skips the
  check on macOS 15); `pip install` the wheel for the browser; build from source for Intel Macs.
- `macos/scripts/build_backend.sh` step 3b: console-script shebangs point next to themselves,
  `direct_url.json` is removed, `_sysconfigdata` loses the builder's uv Python path, and the
  build fails if the builder's home folder is still in any text file. Smoke checks don't write
  bytecode (it would embed build paths).
- Checked: the zipped app, unzipped elsewhere, verifies its signature and its engine serves
  Agentline Studio; no file in the app contains the builder's home folder. Not checked: the
  Gatekeeper prompt on another Mac.
