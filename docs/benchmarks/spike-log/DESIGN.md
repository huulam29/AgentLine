# Experiment design: agentline vs Claude Code subagents on spike-log's shortlist

Same for both sides:
- Start: spike-log `main` at f559c22 (GitHub), from one local bare copy (`origin.git`).
- Work: 5 of the shortlist tasks (`shared/tasks5.md`: 1, 11, 14, 16, 55), word for word; cut from 10 at the owner's request.
- Team: a manager (briefs), two developers at a time, one QA at a time, max 2 rework rounds per task.
- Role instructions: `shared/manager.md`, `shared/dev.md`, `shared/qa.md`, word for word; each side adds
  only the wiring it needs (agentline: templated task item and JSON answer; Claude Code: worktree paths).
- Model: Claude Sonnet 5.5 (`sonnet`) for every role, through the same Claude Pro login.
- Tools: Read/Grep/Glob, Edit/Write, Bash for developers; read + Bash for QA; read-only for the manager.
- Output: one local branch per task. Nothing is pushed; no pull requests.
- Both runs started within ~5 minutes of each other (Claude Code 02:49 UTC, agentline 02:54 UTC after a
  setup fix), so they share the same usage-limit windows.

Differences that are part of what is compared, not removed:
- agentline: the graph is fixed (plan -> build x10 -> QA x10 -> gather -> rework loop); each step is a
  fresh `claude -p` session in its own worktree; a rework round re-runs every task's step (passed tasks
  are told to change nothing).
- Claude Code: one long session; the main agent decides the order and calls `dev`/`qa` subagents.

Measured:
- Tokens, model turns, tool calls: `tokens.py` reads both sides' Claude Code transcripts
  (~/.claude/projects/...) the same way.
- Wall time, human interventions (restarts after usage limits, setup fixes), setup steps.
- Quality: per branch, tests and lint re-run by me; a blind review by a separate agent that sees the
  branches as "X" and "Y" (random per task); whether all 10 branches merge together.
