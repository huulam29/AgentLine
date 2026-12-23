# Phase 116: an AI answer that was cut off

Approach: Direct (a bug fix).

- Direct model calls note where the answer stopped (`runner_meta.<label>.cut_at`, tokens) when it reached `max_tokens`.
- A step with an `output_schema` used to send half an answer back for "repair" with the same limit, fail, and try again up
  to three times, each paid. Now the second call asks the same question with twice the room. Cut again: the step stops
  at once, with the reason and what to do in plain words (`modelerrors`).
- A plain text answer is kept, and the Result card and the approval card say that it is
  incomplete, until a person corrects it at the approval.

Limits: a model whose own maximum is under twice the limit may refuse the second call; the step then fails with the
provider's message. Coding tools (Claude Code, Codex) don't report a cut answer, so nothing changes for them. Tested with a stand-in AI server only. The Approvals list and the chat apps don't show the
notice, only the run's page.
