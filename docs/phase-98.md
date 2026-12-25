# Phase 98: Ask for changes

Approach: Spec Kit (`specs/027-ask-for-changes`, Lane 2, written by hand). Built under the user's blanket
permission of 2026-12-23; for review.

One step from "nearly right" to a changed result, on a finished run or instead of approving.

- `tryagain.ask()` rejects a waiting approval through `App.reject` (approvers, audit) after checking that a
  new run could start, then starts it with `feedback` and `last_result` (`{step: text}`) in its input.
- `tryagain.section()` adds to an AI step's instructions, when the step wrote the last result: that result,
  and the words when no step of the pipeline reads `payload.feedback`. Nothing in anyone's pipeline has
  to change; an instruction that names `payload.last_result` gets nothing added. A first run's
  instructions are the same as before.
- Try again on a rejected run gives the last result too.
- `changes` in a run's detail and in each approval: null, or the acting steps that run again.
- `POST /runs/{id}/changes`, Chat `ask_changes`, audit action `ask-changes`.

Limits: a result over 60,000 characters is left out whole; not offered on the runs of a list; chat apps
have only `/again` on a rejected run; a probe of a changed run doesn't add the section. How well a real
model keeps the rest of a text unchanged is not tried: only stand-ins ran here.
