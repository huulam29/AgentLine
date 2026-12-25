# Phase 118: when the engine can't start

Approach: Direct (wording and an earlier check).

- A port that another program uses: `serve` printed a sign-in link that could never work and then a raw `Errno 48`. It now
  checks the port first and names a free one: `another program is using port 8080. Use another one: agentline serve --port
  8081` (`cli/ports.py`). The program that has the port is not named.
- Agentline already running on the same data folder: the message now says which address to use, or to stop that one.

Tried by hand on macOS. On Windows, only the code path is there (no address reuse), not tried.
