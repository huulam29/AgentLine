# Phase 62: 1.0 review fixes (dry run, timeouts, triage, local API security)

Approach: Direct (user asked to proceed without approval).

A hands-on review for a 1.0 release for non-developers found the bugs below. Each fix has
tests.

## B2. Dry run refused pipelines whose harness isn't set up

`POST /api/dryrun` reused full validation, including harness/model resolution, so on a fresh
install the ticket-to-eod template answered 422 "Unprocessable Entity" with file paths.

- `validate_spec` / `check_spec` take `readiness=False`. That skips whether each node's harness,
  model and key are set up. Structure, data flow, loops, gates, MCP names and skills are still
  checked.
- `dryrun.stub_ai` compiles a copy where every agent runs the stub runner `dry-run` and LLM
  routers compile as plain routers. The dry run replaces router handlers anyway, so nothing
  resolves a harness, model or key.
- The 422 body is `{message, issues: [sentence], problems: [{line, where, message, hint, text}]}`.
  `message` reads like "The pipeline can't be dry-run: 2 problems to fix first.", and each issue
  reads like "Line 12, node plan: Unknown harness 'x'. Pick from Settings → Harnesses / Models.".
  No file paths.
- Web: `api.ts errorMessage` shows `detail.message` (and the first item of FastAPI's list
  errors) instead of the status text. A non-JSON error body still gives an `ApiError`.

## B8. Dry runs looked like real runs in the log

- `logs.dry_run_logging()` sets a context variable for the whole dry run. `DryRunFilter`, on
  the ring buffer (Logs page) and the stream handler, prefixes every record with `[dry run] `.
  The worker's tasks and threads inherit the variable.
- Dry-run artifacts go to the scratch folder (`App(artifact_root=scratch/artifacts)`), not
  `~/.agentline/artifacts`. The run lives in a scratch ledger, so it never shows in run lists or
  costs. A test checks the real ledger stays empty.

## B3. The Chat could hang for minutes

The model SDKs default to a 600 s timeout. `modeltimeout.py` sets one request timeout for every
direct model call: `model_timeout(params)` is the node's `with: {timeout}`, else
`AGENTLINE_MODEL_TIMEOUT` (environment or secrets file), else **60 s**.

- `chat_harness.build_model` passes the timeout to `AsyncOpenAI` and `AsyncAnthropic`. A timeout
  anywhere in the cause chain (`is_timeout`) is user-side, so no App report is made. The Chat
  answers 504 "The model didn't answer within 60 s. Try again or pick another model in Chat
  uses."
- The `llm` and `anthropic` runners fall back to the default timeout, not 300 s or 600 s, when
  the node sets none. A timeout raises `ModelTimeout` (a retryable `RunnerError`) with the same
  message.
- `assistant._ask` (used by triage, review, advisor and probes) gives direct runners the model
  timeout instead of the 5-minute CLI timeout. `ModelTimeout` becomes a 504. Image transcripts
  on the built-in harness use the model timeout too.
- Tests use a fake server that accepts and never answers, with a 0.5 s timeout.

## B7. Triage called a model for configuration failures

- `triage.classify_locally(error)` recognises these failures from the error text with no model
  call and no cost:
  - MissingCredentials and "X is not set / must be set": Settings → General → Other keys, or
    GitHub.
  - A model key that isn't set, or a model API 401/403: Settings → Models.
  - A harness that isn't set up or is unknown: Settings → Harnesses.
  - A missing or unknown model.
  - An unknown pipeline.
  - A SpecError or ValidationError: fix it in the editor (verdict `ai-instruction`).
  - HTTP 401/403 from an integration, with the service and key guessed from the URL.

  The record gets the verdict, a plain summary, a `fix` naming the setting (also at the top of
  `reasoning`, which the UI already shows), `local: true`, and the retry card.
- A model triage has an overall timeout (`AGENTLINE_TRIAGE_TIMEOUT`, default 180 s). When it
  passes, the record ends `failed` (the existing failure status, which the UI already shows as
  "Triage failed") with the reason in `error`. The harness and model are saved before the call.
- A `running` record that no one is working on and that is older than the timeout plus 60 s
  (the engine stopped mid-triage) reads as `failed` ("interrupted"). Triaging it again redoes
  it.

## A10. Local API security

This builds on decision 82 (off-localhost token), phase 54 (sign-in screen) and spec 007 (people
tokens).

- **`agentline serve` always has a token.** On localhost with no `AGENTLINE_API_TOKEN`,
  `session_token` makes one per start. It is passed to `create_server(token=...)` and not
  written anywhere. `serve` prints `serve: open http://127.0.0.1:8080/#token=... to sign in`.
  An in-place restart (`POST /api/engine/restart`) puts the token in the environment just
  before `execv`, so open pages stay signed in. People tokens and the shared token work as
  before (`api/identity.py` is unchanged).
- **Web**: `takeTokenFromUrl()` (in `main.tsx`, before the first render) takes `#token=` from the
  address once, stores it like a typed token, and strips it with `history.replaceState`
  (`#token=x&/runs` keeps the route). The sign-in screen says where to find the address.
- **Host check** (`create_server(allowed_hosts=...)`; `serve` always passes a list): a request
  whose Host isn't allowed gets 421 with a hint about `--allow-host`.
  - Always allowed: loopback names and IP literals. A DNS-rebinding page always arrives under the
    attacker's host name.
  - Also allowed: the `--host` that `serve` binds to (unless a wildcard), `--allow-host NAME`
    (repeatable) and `AGENTLINE_ALLOW_HOSTS=a,b`. `*` turns the check off.
  - Not checked: `/webhooks/*` (signed) and `/healthz`, so webhooks keep working through a
    tunnel under any name. To open Studio through a tunnel such as ngrok or Cloudflare, start
    `serve --allow-host your-tunnel.example`.
  - `allowed_hosts=None` (tests, `api/dev.py`) turns the check off.
- **Origin check** on `/api`: an `Origin` that is neither same-origin nor a loopback or allowed
  host gets 403, and so does `null`. The Vite dev server (`localhost:5173`) passes.
- **Mac app**: unchanged and still works. It starts the engine with `AGENTLINE_API_TOKEN` and
  `--host 127.0.0.1`, injects the token into localStorage before the page loads
  (`StudioWindow.swift`), and its requests are same-origin on 127.0.0.1.

## Favicon

`web/public/favicon.svg` is the logo mark (the same as `icon.svg`) and `index.html` links it.
`GET /favicon.ico` answers with that SVG (or 204 without a build), so page changes no longer log
a 404.

## Files outside the stated scope

- `src/agentline/pipeline/validate.py`: the `readiness` flag.
- `src/agentline/assistant.py`: the `_ask` timeout and 504 for timeouts.
- `src/agentline/vision.py`, `runners/anthropic.py`, `runners/common.py`.
- `web/src/main.tsx`, `web/src/lib/triage.ts` (type fields), `web/index.html`.
- `web/src/components/SignIn.tsx`: one sentence about the sign-in address. This is the only
  edit under `components/`.
- `tests/cli/test_serve_parity.py`: the restart test keeps the environment clean.

## Not done

- The web triage card doesn't show `fix` separately; it shows it through `reasoning`.
- The Host check doesn't compare ports. It only matters for host names, and the port adds
  nothing against rebinding.
- None of this has been tried against a real provider or through a real tunnel.
