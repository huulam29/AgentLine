# Phase 80: install with Homebrew

Approach: Direct (Lane 0: release packaging and docs).

- The Mac app installs with `brew install --cask huulam29/agentline/agentline`, from the tap
  repository [huulam29/homebrew-agentline](https://github.com/huulam29/homebrew-agentline)
  (`Casks/agentline.rb`). It downloads the release's `Agentline-<v>-mac.zip`, needs Apple
  silicon and macOS 15, and its caveats tell users about Open Anyway.
- Why a tap and not the official homebrew/cask: the app isn't signed or notarized by Apple, and
  homebrew/cask no longer takes apps that fail Gatekeeper.
- Homebrew 7 loads only trusted third-party taps. Installing by the full name
  (`huulam29/agentline/agentline`) taps and trusts that cask in one step, so users need no
  `brew trust`. The cask keeps the quarantine flag: users allow the app once, as with the zip.
- `zap` removes `~/Library/Application Support/agentline` (pipelines, settings, keys) and the
  app's preferences and caches; plain `uninstall` keeps them.
- New releases: the tap's `autobump.yml` (from `brew tap-new`) runs `brew bump` daily and opens
  a PR in the tap when livecheck finds a newer GitHub release; merge it. Actions in the tap may
  open PRs (repository workflow setting). By hand: `brew bump-cask-pr --version <v>
  huulam29/agentline/agentline`, or edit `version` and `sha256` (the release asset's digest).
- Checked: `brew style`, `brew audit --cask --strict --online` (downloads the zip and checks its
  sha256), `brew livecheck` (1.0.0), the zip has `Agentline.app` at the top. Not checked: a full
  `brew install --cask` (it would put the app in this Mac's Applications folder).
- Not done: the `agentline` command through Homebrew (a formula would need every Python
  dependency as a resource); `pip install` the wheel stays the way to get it.
