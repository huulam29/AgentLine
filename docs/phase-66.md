# Phase 66: the 1.0 golden path in the web UI

Approach: Direct (user asked to proceed without approval)

Goal: a person with no coding background goes from opening the app to reading a result in under
five minutes, with no terminal, JSON or YAML: connect an AI provider, pick a template, fill a
form, run, approve, read the result. Branch `phase-66`. Web (`web/src/**`) plus one small API.

## What changed

1. **Pipelines home** (`components/Home.tsx`, `lib/templates.ts`). `#/pipelines` with no
   pipeline picked is a page of cards: name, the pipeline's `description:`, its last run with the
   status word (`<Status>`, numbered like the run list: "Last run #3"), "N to fix" when it has
   issues, Open and Run. Import and **New pipeline** sit in the toolbar. The editor (with the
   pipeline list on the left) opens at `#/pipelines/<name>` as before.
2. **Template gallery.** New pipeline opens a card per packaged template: a title
   ("Ticket to EOD"), a one-line description (the "(needs Claude Code)" suffix is dropped since
   the card says it), and what it needs: "Works with any AI provider" or "Needs Claude Code,
   GitHub and Jira". `summarize-and-approve` is first and marked **Start here**; templates that
   need only a provider come next. Choosing one asks only for a name (suggested from the
   template, `-2` when taken; the same name rule as the engine), creates it and opens it. With no
   pipelines at all, the home page is the gallery inline ("Make your first pipeline"). The
   command palette has **New Pipeline…** (`#/pipelines?new`).
3. **Templates API** (`src/agentline/api/templates.py`, registered in `api/server.py`):
   `GET /api/templates` -> `[{name, description, needs, starter}]`, the starter first; `needs`
   is read from the template text (a `harness: claude-code`, `github.*` actions or the `gh` CLI,
   `jira.*` actions or a Jira trigger). `POST /api/templates/{template}/create {name}` copies it
   with `templates.copy_template` into `<pipelines>/<name>/`, records history, and returns the
   editor name (`<name>/pipeline`); 409 when the name is taken, 422 for a bad name, 404 for an
   unknown template. Nothing existed for the web before (only the CLI's `agentline new`).
4. **Top bar for 1.0** (`lib/nav.ts`, `components/MoreMenu.tsx`): Pipelines, Runs, Approvals
   (count badge), Settings, then **More** (Problems with its badge, Lessons, Insights, Costs,
   Logs, App reports, each with a one-sentence description; the More button carries the
   Problems count and is highlighted while one of its pages is open), the command palette and
   Chat. Every `#/...` route is unchanged; the command palette keeps every entry and gains
   Insights and New Pipeline….
5. **First-run setup is one step** (`components/SetupDialog.tsx`, `lib/setup.ts`): "Connect an
   AI provider" (the same Add models steps: Claude subscription sign-in, an OpenRouter /
   Anthropic / OpenAI key, Ollama or another local server). The AI tool (harness) is picked
   without asking (`defaultChoice`): the saved one while it can run, else `builtin` when it has a
   model, else the first that can run (Claude Code for a Claude subscription alone, whose models
   the built-in harness can't call). It moves on by itself once models are added, or with
   Continue. Then "You're connected" offers **Try the starter pipeline**: it finds the pipeline
   made from `summarize-and-approve` (or creates it) and opens Start run. The harness choice stays
   in Settings > AI tools and the Chat panel.
6. **Plain words** (`lib/words.ts` `TERMS`, `nodeKindWord`, `listWords`): "Harnesses" ->
   "AI tools" (Settings tab and page, Add an AI tool, picker entries, the node inspector's field,
   help texts), a gate node shows "Approval step" (graph node and the add-node menu), the dry
   run's "Payload" -> "Input", Approvals says "runs waiting for your OK" and "at step X",
   notifications say "approval" instead of "gate". Internal names, API fields, routes, config
   keys, aria-labels and test ids are unchanged.
7. **Empty states.** Runs with nothing picked says what to do next with a button (no pipelines:
   Make a pipeline; no runs: Start a run; else pick one or start one, `components/RunsHome.tsx`).
   Approvals with nothing waiting explains that runs stop there at an approval step, with
   Start a run.

Styling uses theme tokens only (two new sizes in `theme.css`: `--size-home-card`,
`--size-home`). The hardcode lint reports the same 3 pre-existing values in `lib/badge.ts`.

## Tests

`lib/nav.test.ts` (top bar and More items, badges, every page has a palette command),
`lib/templates.test.ts` (card order, titles, needs line, names, last runs, starter lookup),
`lib/setup.test.ts` (rewritten for the one-step setup), `lib/words.test.ts` (terms),
`tests/api/test_templates.py` (list, create, name conflicts, bad names, unknown template).
Checked by hand against the dev server on an empty pipelines folder and a scratch
`AGENTLINE_HOME`: the gallery inline, setup -> Continue -> Try the starter pipeline (created it
and opened Start run with it), New pipeline with a taken name, the More menu, Approvals and Runs
empty states, Settings tabs.

## Not done / limits

- **Run on a pipeline card opens Start run with the first pipeline selected**, not that card's:
  `StartRunDialog` (in `components/StartRun.tsx`, owned by a parallel phase) has no way to
  preselect one. A `pipeline` prop (or reading `#/runs/new?pipeline=`) there would finish it;
  the cards and Try the starter pipeline already go through `#/runs/new`.
- The editor's Defaults section still says "Defaults" / "Harness" (`components/Editor.tsx`,
  out of scope here); `TERMS.defaults` ("Default AI") and `TERMS.harness` are ready for it.
- Nothing moved into Settings > Advanced: everything not in the top bar is under More, so
  Settings > General (phase 65) is untouched.
- A Claude subscription alone makes the Chat use Claude Code, but the starter's agent step
  names no harness and runs on `builtin`, which can't call subscription models, so the starter
  likely needs an API key or Ollama there (not run against a real model here; an engine question
  for a later phase).
- Pipeline descriptions on the home page are fetched one pipeline at a time
  (`GET /api/pipelines/{name}`); `GET /api/pipelines` doesn't return `description`.
