Approach: Direct (user asked to proceed without approval; review findings act as the spec)

# Phase 70: web UX fixes from the rc.1 peer review

Branch `phase-70`. Source: the rc.1 peer review (UX walkthrough, heuristic findings, copy and
accessibility notes, bugs 4, 5, 7, 8, 10, 11). Phase 69 (engine: `rejected` status, triage
opt-in) and phase 71 (Needs-setup Fix buttons, restore, setup forms) ran in parallel; this phase
did not touch `Preflight.tsx`, `BackupNow.tsx` or the setup forms.

## What changed

| Review finding | Change | Where |
|---|---|---|
| Reject shown as Failed / red / "Fix with Chat" | Status `rejected` (word "Rejected", tone `stop`: neutral, `--status-stopped`, `ban` icon). Runs and gates that ended `dead` only because a person rejected them (before phase 69) show as rejected too (`shownStatusOf`, `runRejection`). No Fix with Chat, no triage panel, banner and Result say who rejected and why. Run filter and the node counts include it. Unknown statuses fall back to the neutral `wait` tone and a readable word. | `lib/words.ts`, `lib/runs.ts`, `lib/result.ts`, `Icon.tsx`, `RunView.tsx`, `RunResult.tsx`, `theme.css` |
| No feedback after Reject | Toasts (`components/Toasts.tsx`, `lib/live.ts toast`), the gate box goes at once, every view reloads (`runsChanged`) | `RunResult.tsx GateDecision`, `Approvals.tsx` |
| Approval banner shows only the summary | The output of the step(s) leading into the gate, every field in declared order (`gateInputs` + `orderFields`/`schemaOrder`), Markdown, folded past 12 lines / 900 chars | `lib/result.ts`, `RunResult.tsx useGateOutput` |
| Who rejected and why | `GET /api/approvals/history` (audit rows `approve`/`reject`: run, pipeline, step, by, comment, at, via); Approvals "Recent decisions" | `api/runs.py`, `Approvals.tsx`, `lib/approvals.ts` |
| Approvals led with run ids | Pipeline title + run number, one-line summary of the question, "waiting 3 min ago"; the full question behind "Show everything to approve"; run id in a link at the bottom | `Approvals.tsx`, `lib/approvals.ts` |
| Run list and badges lag the header (bug 10) | One `agentline:runs-changed` event: sent after approve/reject/start/retry and when the open run's `status@updated_at` changes; the run list, Approvals page and top-bar counts reload on it | `lib/live.ts`, `App.tsx`, `RunView.tsx`, `StartRun.tsx` |
| Harness jargon | "AI tool" in the Chat, node and defaults pickers (`harnessTitle`: Claude Code, Codex, Built-in, ...); Chat intro and starter suggestions rewritten; 15 engine messages "Settings → Harnesses" now "Settings → AI tools" | `Assistant.tsx`, `AiPicker.tsx`, `SettingsExtra.tsx`, `lib/ai.ts`, engine strings |
| Raw fields in the editor | Plain labels and help for every node field (`lib/fieldWords.ts`); fields outside a small basic set sit under Advanced with their YAML key; pipeline panel says the trigger in a sentence, raw trigger / version / max_turns under Advanced; router and link fields in words | `Panels.tsx`, `Editor.tsx` |
| `{{...}}` on graph cards | `nodeLine`: the step's `description`, else a plain sentence ("Runs a command", "Waits for your approval"), templates stripped | `lib/fieldWords.ts`, `lib/graph.ts` |
| Config path heads every Settings tab | Removed from the toolbar (General already shows it with Copy / Show in folder) | `Settings.tsx` |
| Spaces silently disable Create | Typed names become a slug (`slugName`), "It will be saved as my-nightly-tests", errors shown in the field's help with `aria-invalid`; Create is never disabled by the name | `Home.tsx`, `lib/templates.ts` |
| Static "Needs Claude Code" | `/api/templates` adds `ready` and `missing` from the same preflight a run start uses; cards say "Ready to use" or "Needs Jira" | `api/templates.py`, `lib/templates.ts` |
| Light theme unreachable (bug 5) | `lib/theme.ts` sets `data-theme` from `prefers-color-scheme` before the first paint and follows changes; light `--status-attention` darkened to #8f5400 (4.99:1 on raised) | `main.tsx`, `theme.css` |
| Start box announced as "message" | Labelled by the visible "Input", described by its help and the error | `StartRun.tsx` |
| Emoji-only rating buttons | Icon + "Good" / "Not good" (also Insights headers and the Chat card title) | `RunFeedback.tsx`, `Insights.tsx`, `lib/assistant.ts` |
| Nav unreachable at 420 px (bug 7) | Below 640 px the links and More collapse into one Menu button (current page as its label) with every page | `MoreMenu.tsx compact`, `lib/nav.ts menuCount`, `styles.css` |
| Sign-in link in an open tab (bug 4) | `hashchange` takes the token and restarts the session | `App.tsx` |
| Logs Follow turns off on a resize (bug 11) | Only a scroll up with the box's size unchanged turns Follow off (`scrolledUpByUser`); a ResizeObserver keeps a following view at the bottom | `Logs.tsx`, `lib/logs.ts` |
| Sign-in paragraph for four audiences (H13) | Leads with "Open the sign-in link"; the rest under "Other ways to sign in"; no wrong `~/.agentline` path | `SignIn.tsx` |
| Metrics next to the Result (H11) | Metrics and the step table fold under "Details: time, cost and each step" | `RunView.tsx` |
| Slug titles (H12) | Pipeline titles on home cards, run names and Approvals (`pipelineTitle`) | `Home.tsx`, `RunView.tsx` |
| Version "unknown" while loading | "…" until the status arrives | `SettingsExtra.tsx` |

## Checks

- `cd web && npx vitest run`: 41 files, 330 tests passed. `npx tsc --noEmit`: clean.
  `npm run build`: built.
- `uv run pytest tests/api/test_runs_api.py tests/api/test_templates.py tests/test_preflight.py
  tests/test_clean_install.py tests/ai/test_triage.py tests/ai/test_builtin_only.py`: passed.
- `lint_hardcodes.py web/src`: OK (the tab-badge SVG's icon colours are marked
  `ds-allow-hardcode`: a data URL can't read CSS variables).
- Contrast (`contrast.py`), both themes: text, accent and status tones against page, panel,
  rail and raised surfaces are at least 4.5:1 (lowest: light attention on raised 4.99:1, light
  accent on raised 4.75:1); `--status-skipped` stays decorative only.
- By hand in the built-in browser on a scratch data folder (one real AI run of the starter):
  hash sign-in, gallery readiness, slug name, editor Advanced, plain graph cards, approval
  banner with the full output, Reject toast + neutral Rejected run, Approvals with recent
  decisions and instant badge update, light theme, 420 px Menu.

## Left

- Native `<select>` elements remain (Chat pickers, run filter, Start run, editor); replacing them
  with a listbox component is its own piece of work.
- Problems still opens an entry for a rejection, and triage still runs, until phase 69's engine
  changes land; the web already treats the run as Rejected.
- The minimap keeps React Flow's dark mask in light mode.
