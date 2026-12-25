# Phase 111: setup with only a Claude subscription

Approach: Direct (a bug fix, found by walking setup with a stand-in `claude`).

- **Installed counted as ready.** `setup.status` called the Claude subscription usable as soon as the `claude` program was
  there. Someone signed out never saw "Connect an AI provider", was offered Continue, and their first run failed. Setup
  now asks `readiness.claude_login`, as Settings and the model pickers already did. Claude Code also counts with an
  Anthropic key and no login.
- Connect showed the same instruction twice and kept "Claude Code is signed out" after signing in.

Someone who had set the app up and is signed out of Claude Code, with no other provider, now sees the setup window on
the next start.

Left out: a Sign in button. `claude auth login` opens a browser on the person's own account, which can't be tried here.
