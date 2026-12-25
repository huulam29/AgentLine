# Implementation Plan: Ask for Changes

**Branch**: `phase-98-ask-for-changes` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Lane 2**: Q1 yes (API route, Chat action, payload field), Q2 no (answered in the spec), Q3 no, Q4 yes
(it rejects approvals), Q5 yes; override 5 (Q1 and Q4).

- `tryagain.py`: `last_results(app, tx, run)` (agent steps among `runtitles.result_steps`, else the agent step
  that finished last), `offer(app, tx, run)` (None, or the acting steps that repeat), `ask(app, ...)`.
  `payload_with_feedback` sets `last_result`; `_is_try_of` ignores it.
- `pipeline/compile.py`: after a step's instructions are rendered, `tryagain.section(...)` is appended. It is
  never rendered as a template, so braces in a result do nothing.
- `api/runs.py`: `POST /runs/{id}/changes`; `changes` in the run detail and in each approval.
- Web: `AskChanges.tsx` under a finished result; a button beside Approve / Reject that uses the same box.
- Chat: `ask_changes {run, feedback, node?}`.

**Constitution check**: durability: rejecting and starting are two transactions, the first of which leaves
a state the UI already recovers from (rejected, Try again). Gates: only `App.reject`, never around it.
Secrets: nothing new is stored that the run's artifacts don't hold. Tests first for FR-002 and FR-004.
