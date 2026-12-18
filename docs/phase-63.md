# Phase 63: run screens and Chat for people without a coding background

Approach: Direct (user asked to proceed without approval)

Web only (`web/`); no engine or API changes. Branch `phase-63`.

## What changed

1. **Gates are approved in the run view.** The "Next (CLI only): agentline approve …" banner is
   gone (the Mac app never installs that command). A waiting gate shows its prompt (Markdown) with
   a comment box and Reject / Approve in a banner under the run toolbar and in the gate's node
   panel (`components/RunResult.tsx` `GateDecision`, `lib/result.ts` `waitingGates`; the prompt is
   the execution's `detail.prompt`). It calls the existing `POST /api/runs/{id}/approve|reject`
   (`api.approve` / `api.reject`) and polls again right away.
2. **Result.** A finished run's detail panel opens with a Result section: the outputs of the
   graph's last steps that wrote one (no outgoing edge, loop edges ignored; else the step that
   finished last with an output; transcripts/attachments skipped), loaded from `/api/artifacts`.
   Strings render as Markdown, objects as labelled fields, lists as bullets (`ValueView`). Copy
   and Save (`.md` when the text uses Markdown, else `.txt`, through `lib/download.ts` so the Mac
   app shows a Save panel). A failed run says "The run failed at step X. <sentence>" in the banner
   and the panel, with the raw error under Technical details; a rejected gate says so.
3. **Start run form** (`components/StartRun.tsx`, `lib/startForm.ts`). A JSON start input is a
   form with one labelled field per top-level template key: text, long text (textarea for long
   values or keys like description/body/prompt), number, checkbox, list (one item per line),
   advanced JSON for nested values. With an empty template the fields come from what the
   pipeline reads (`fields`). "Edit as JSON" switches to the raw text and back; keys without a
   field are kept. Errors are sentences with line and column ("a field name must be in double
   quotes, like "title" (line 1, column 3)"). Text input is a large text box.
4. **Markdown** (`lib/markdown.ts` parser to a tree, `components/Markdown.tsx` renders React
   elements; never `dangerouslySetInnerHTML`): paragraphs, headings, bold, italic, inline code,
   code blocks, bullet/numbered lists (nested by indent), quotes, rules, links (https only,
   `target=_blank`; the Mac app opens them in the default browser). Used by Chat replies, the run
   Conversation's agent messages, gate prompts and the Result.
5. **Plain words** (`lib/words.ts`, display only): `dead` → Failed, `needs-review` → Needs you,
   a waiting gate → Waiting for approval (a waiting chat node → Waiting for your reply), `failed`
   (backing off) → Retrying, others capitalised. `<Status>` / `<StatusIcon>` use it by default.
   Runs are named "<pipeline> #<n>" (n per pipeline by creation order) with the id as secondary
   text, in the run list and the run toolbar (`lib/runNames.ts`; the list now fetches the last
   500 runs and filters by status on the client, so numbers count all runs).
6. **Readable graph** (`components/FitReadable.tsx`, `lib/viewport.ts`). Editor and run view open
   the graph fitted only down to 80 % zoom (labels stay about 10 px); a graph taller than that
   starts at the top and the wheel scrolls (`panOnScroll`; pinch or Ctrl+wheel zooms). Runs once
   per pipeline / run, so edits and polls don't move the view. The Controls' fit button still
   fits everything.

Run feedback (phase 58: ratings, Report, metrics) is unchanged and still shown in the run panel.

## Tests

`lib/markdown.test.ts`, `lib/words.test.ts`, `lib/result.test.ts`, `lib/startForm.test.ts`,
`lib/viewport.test.ts`. Checked by hand against the dev server with a gate pipeline (form, JSON
error, approve from the banner, Result with Copy/Save), a failing one, and the 9-node
ticket-to-eod graph.

## Not done / limits

- Run numbers count the newest 500 runs; past that, old runs drop out and numbers shift.
- The Chat's Markdown was checked by unit tests only (no model connected in the check).
- Markdown tables are shown as plain lines.
