# agentline

Agentline runs **pipelines of AI steps with you in charge**. You describe a job as a series
of steps (an AI writes, reviews or codes; an action opens a pull request or updates a ticket;
a stop waits for your approval), and agentline carries it out reliably, on your own computer.
Nothing reaches production without your OK, and a crash never makes a step run twice.

It comes as a **Mac app** (Agentline Studio) and the same screens in a web browser: connect an
AI provider, pick a template, run it, approve, and read the result, with no code or config files.
**Download:** [Agentline for Mac](https://github.com/huulam29/AgentLine/releases/latest) (Apple
silicon, macOS 15+; not signed by Apple yet, so macOS asks you once to allow it), or with
Homebrew: `brew install --cask huulam29/agentline/agentline`. Or `pip install` the package
from the release page and use it in a browser. The
[user guide](docs/user-guide.md) has the steps.

## Get started

- **Using the app:** read the [user guide](docs/user-guide.md): install (download the Mac app,
  build it, or use a browser), connect an AI provider, run the starter pipeline, approve, read the result.
- **Building the Mac app:** [macos/README.md](macos/README.md).
- **What changed:** [CHANGELOG.md](CHANGELOG.md). This is version `1.0.0`.

## Results on a real project

We pointed agentline at [spike-log](https://github.com/huulam29/spike-log), a real macOS app, and
compared it with Claude Code running the same team (a manager, 2 developers, QA) as subagents.
Same tasks, model (Claude Sonnet), Claude login and role instructions; tokens counted the same way
for both; quality scored by a separate reviewer that didn't know which side wrote which code.

| 5 features | Agentline, round 1 | Agentline, round 2 | Claude Code subagents |
|---|---|---|---|
| Blind review (of 200) | 148 | **165** | 158 (153 in round 1) |
| Input / output tokens | 5.29 M / 61 k | 8.56 M / 92 k | 8.39 M / 97 k |
| Cost at API prices | $3.62 | $5.00 | $4.44 |
| Restarts after the usage limit | 1 by hand | **0** (waited by itself) | 1 by hand |

Round 2 added what round 1 taught us (QA sees each developer's report, rework redoes only what QA
sent back, usage limits are waited out). Its quality lead is small: the same Claude Code code
scored 153 and 158 from two reviewers. Round 1's token saving came mostly from doing less.

Then agentline shipped the whole 10-feature shortlist from one instruction as one pull request,
[spike-log#29](https://github.com/huulam29/spike-log/pull/29): 2 h 17 min, $12.89, 20 commits,
378 tests passing, with one intervention from us (tasks can't yet depend on each other) and one
flaky test fixed by us afterwards. Full report, data and method:
[docs/benchmarks/spike-log](docs/benchmarks/spike-log/README.md).

## For developers

Open-source, self-hosted platform for running multi-agent software-delivery pipelines.
Each box in a pipeline is a step (an AI agent, an action, an approval gate, a router or a
wait), linked into a graph defined as YAML in your repo, with a visual editor on top. The
engine is durable: runs survive crashes without duplicating side effects or repeating paid
LLM calls.

```yaml
nodes:
  plan:      { type: agent, harness: claude-code, prompt: prompts/plan.md, in: [ticket], out: plan }
  implement: { type: agent, harness: claude-code, prompt: prompts/implement.md,
               in: [plan, review?], out: branch, workspace: { type: container } }
  open_pr:   { type: action, uses: github.open_pr, in: [branch], out: pr }
  await_review: { type: wait, for: github.review, in: [pr], out: review }
  route:     { type: router, switch: review.state }
  approve:   { type: gate, prompt: "Deploy to EOD?" }
  deploy:    { type: action, uses: env.deploy, with: { env: eod }, in: [branch] }
edges:
  - plan -> implement -> open_pr -> await_review -> route
  - { from: route, to: implement, when: changes_requested, max_loops: 3 }
  - { from: route, to: approve, when: approved }
  - approve -> deploy
```

Full example: [examples/ticket-to-eod/](examples/ticket-to-eod/). Design:
[ARCHITECTURE.md](ARCHITECTURE.md).

### What's in the engine
- **Durable engine**: per-node state machine on SQLite (Postgres is experimental: CI runs the
  ledger and crash tests on it, nobody runs it daily; SQLite is the supported store), leases with
  fencing, retries with backoff, budgets, an effect guard so a crash never opens a second PR or
  deploys twice, waits and human gates that park without holding a worker.
- **Pipelines as YAML**: agents, actions, routers, bounded loops, gates, waits; a validator
  with line numbers that enforces "a gate before every deploy".
- **Runners**: Claude Code (headless), Codex, Aider, Anthropic API, Python, shell.
  **Workspaces**: a git worktree per step, locally or in a Docker container.
- **Integrations**: Jira and GitHub actions, signed webhooks, polling fallback, Kafka
  source, cron schedules.
- **Artifacts**: content-addressed, summarized, with lineage; large inputs passed by path.
- **Operations**: `agentline` CLI, audit log, JSON logs, secret redaction, a React Flow
  editor that round-trips YAML with comments, and a live run view.

### Install the `agentline` command

```bash
uv tool install --editable '.[server]'   # from the repo root; follows code changes
uv tool update-shell                     # puts ~/.local/bin on your PATH (new terminal after)
```
Or run it without installing: `uv run agentline ...` from the repo. The Mac app
(`macos/README.md`) bundles its own engine and doesn't need either.

### Quickstart

```bash
uv sync --extra server
agentline templates
agentline new ticket-to-eod pipelines
agentline validate pipelines/ticket-to-eod/pipeline.yaml
agentline serve --open            # webhooks + editor + run view on http://127.0.0.1:8080
```

Proof that it holds up: [demo/README.md](demo/README.md) (a naive worker duplicates PRs
under `kill -9`; agentline doesn't) and [docs/phase-9.md](docs/phase-9.md) (the full
pipeline end to end under chaos). One real Claude Code run: [docs/real-run.md](docs/real-run.md).

### Development

```bash
uv run pytest                     # ~520 tests (~70 s); chaos and e2e runs included
uv run ruff check . && uv run ruff format --check .
cd web && npm ci && npm test && npm run build
```

See [CLAUDE.md](CLAUDE.md) for layout, conventions and gotchas.
