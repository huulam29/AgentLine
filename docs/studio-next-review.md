# Review notes: `feature/studio-next`

Built on 2026-12-23 under the owner's blanket permission, local only: nothing pushed or published.
Aim: someone with no coding background gets from an idea to a checked result in the web app.

## Try it (throwaway data, stand-in AI, no keys)

```bash
cd web && npm ci && npm run build && cd ..
uv run python -m demo.studio        # prints a sign-in link
```

Its answers are canned. For real ones, run `uv run agentline serve` with your own provider. Your
ledger is upgraded to migration 3 the first time (a backup is made first), so try the demo before.

## What to look at, in order

1. **Today** (first page), then **Runs**: names instead of numbers, search, pin, archive.
2. **Pipelines > New pipeline**: eight everyday templates, "Try it with an example".
3. **Start a run**: drop a Word, Excel or text file on the box.
4. A finished run: tables, Save as Word / Excel-ready CSV, "Saved as ..." when it made a file.
5. A pipeline's **Steps** tab: Add a step, Put in a value, Try this step.
6. **Run on a schedule** on a pipeline card, and More > Scheduled.
7. `?` in the top bar: the guide in the app.

Phase notes: `docs/phase-81.md` to `docs/phase-88.md`; specs 013-020.

## Please decide or check

- No prompt of the new templates has been run on a real model.
- Email was tested against a test mail server only; no real account.
- Exported Word files were opened with macOS `textutil`, not with Word or Google Docs.
- Decisions made for you are in ARCHITECTURE.md §12, rows 95-99.
- An independent security review was started but not finished (usage limit).
  The code to read first: `integrations/webpage.py`, `textfiles.py`, `steptext.py`, `trystep.py`.
- Until this branch, one test ran the real `claude` program installed on this computer, on its
  owner's login, on every full test run. `tests/conftest.py` now prevents that.

## Unfinished, not merged

Work of helpers that stopped at the weekly usage limit, on local branches with worktrees under
`.claude/worktrees/`:

- `phase-89-batch-runs`: run a pipeline over a list or spreadsheet (ledger part only).
- `phase-90-compare-runs`: a result-first run page, compare two runs (uncommitted, partly built).
- `phase-92-form-builder`: make a pipeline from scratch, edit a form's questions (server part only).
