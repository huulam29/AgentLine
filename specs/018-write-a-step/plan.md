# Implementation Plan: Write and Try a Step

**Spec**: [spec.md](spec.md). Lane 2 (HTTP API, model calls, over 400 lines).

## Constitution Check

- Durability: no ledger transition changes; a try isn't a run. Pass.
- Secrets: redacted values; MCP off unless `probe_safe`; code-host and chat keys not passed. Pass.
- Tests with fakes only. Pass.
- Chat parity: the Chat already writes instructions and schemas (`pipeline` action with `files`);
  `try_step` is added. Pass.

## Design

1. `steptext.py`: path rules, read, and `overlay()` (a scratch copy with unsaved files) used by the
   checks and the trial.
2. `trystep.py`: `describe()` and `try_step()`, on `probe.replay`.
3. API: `GET /step-text`, `POST /try-step/inputs`, `POST /try-step`; `files` + `base_files` on
   `PUT /pipelines/{name}/model`, `files` on `POST /validate`. All added, none renamed.
4. History: a pipeline in its own folder is logged, shown and restored with the folder's text files.
5. Web: `lib/values.ts`, `lib/answerFields.ts`, `Instructions`, `AnswerFields`, `TryStep`,
   `StepText` (the editor's store of file texts).
