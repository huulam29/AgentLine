# Phase 78: release candidate 3

Approach: Direct (Lane 0: version bump and a packaging bug fix with a test).

- Version `1.0.0rc3` (Python), `1.0.0-rc.3` (web, changelog, tag `v1.0.0-rc.3`).
- The user chose rc.3 over 1.0: 1.0 waits for a test with 5 non-developers and a signed Mac
  download (or a decision to ship 1.0 without one).
- Fix: the wheel had no web UI, so an installed `agentline serve` showed no page. The wheel now
  carries `web/dist` as `agentline/web`; `api/server.default_static` prefers a source checkout's
  `web/dist` and falls back to the packaged copy. `hatch_build.py` adds it to standard wheels
  only, so an editable install from a fresh clone (as in CI) still works, and refuses to build a
  wheel without it: build the web UI before `uv build`.
- Checked: fast suite 1,357 passed (with `claude` off the PATH); web 353 passed, tsc and build
  clean; Mac 58 passed; a fresh install of the wheel served Agentline Studio at `/`.
