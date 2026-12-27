# Review notes: `feature/studio-next`

Built on 2026-12-23 under the owner's blanket permission; published for review as pull request 14.
Aim: someone with no coding background gets from an idea to a checked result in the web app.

## Try it (throwaway data, stand-in AI, no keys)

```bash
cd web && npm ci && npm run build && cd ..
uv run python -m demo.studio --open  # opens your browser, signed in
```

Its answers are canned. For real ones, run `uv run agentline serve` with your own provider. Your
ledger is upgraded to migration 5 the first time (a backup is made first) and the released 1.0.0 then
refuses to open it, so try the demo before.

## What to look at, in order

1. **Today** (first page), then **Runs**: names instead of numbers, search, pin, archive.
2. **Pipelines > New pipeline**: everyday templates with "Try it with an example", or start from scratch
   by writing what the AI should do.
3. **Start a run**: drop a Word, Excel, PDF or text file on the box.
4. A finished run: the result first, tables, Save as Word or Excel-ready CSV, print, compare two runs.
5. At an approval: **Edit** what the AI wrote and approve that, or **Ask for changes**.
6. A pipeline's **Steps** tab: Add a step, edit instructions and questions, Put in a value, Try this step.
7. **Run a list** (the "..." of a pipeline card): one run per row of a spreadsheet.
8. **Run on a schedule**, or for each new file in a folder: More > Scheduled.
9. Delete a pipeline, then **Recently deleted** at the end of Pipelines.
10. A run's **...** menu: **Delete for good** removes what was pasted into it, everywhere.
11. `?` in the top bar: the guide in the app.

## The overnight session (pull request 15, phases 125-142)

1. A finished result: **Run again**, **Use in another pipeline**, **Ask for changes** (earlier steps keep their results),
   then **Version 1, 2, 3** and Compare.
2. Edit a draft at an approval, approve it, then **Teach this step**.
3. **Settings > General**: About you and your work; Backup > **Back up every day** (off until you choose a folder).
4. Start a run: drop a photo, a PowerPoint, an OpenDocument or an RTF file on a box; the usual time and cost.
5. **Runs > Select > Save as table**; Save > Excel file, New email; the step Send an email with an attachment.
6. **Run a list**: drop several files or a folder, one run for each. On the finished list: **Save** (Excel or Word files),
   **Run again**, **Use the results in another pipeline** (try the template One overview from many texts).
7. **Chat**: attach a document and ask about it, or ask to run a pipeline on it.

Not tried for real: reading pictures and suggesting a rule with a real AI model, a real mail app or account, Excel itself, a
cloud folder for backups. To read first: `autobackup.py` (it deletes old backups), `officetext.py`, `writes.py`.

Phase notes: `docs/phase-125.md` to `docs/phase-142.md`; before that `docs/phase-81.md` to `docs/phase-124.md` (there is no 91); specs 013-030.

## Please decide or check

- **The version is still 1.0.0** although the data format is newer (schema 5): raise it before a release.
- **No real AI model ran.** The prompts of the new templates, and how well a model keeps the rest of a
  text when asked for changes, are tried only against stand-ins.
- Ollama was tried with a stand-in only: its setup, the wait for a slow model, and the check for texts it cut.
- **Should a schedule pause itself after several failed runs**, as a watched folder does? For now it only says so.
- **Should the sign-in survive a restart?** `serve` makes a new token at each start and never writes it down, so an
  open tab or a bookmark has to sign in again. `serve --open` is the short way back in; keeping the token in
  `secrets.env` would be the other choice.
- A sleeping computer was imitated by freezing the engine (`docs/phase-120.md`), not by a real sleep.
- Email was tested against a test mail server only; no real account.
- Exported Word files were opened with macOS `textutil`, not with Word or Google Docs.
- The Mac app was built from this branch in a scratch folder: its engine serves the studio and reads a
  PDF, 59 Swift tests pass, the signature is valid. Nobody has opened it, so the macOS question about
  reading a folder, and its notifications, are unseen.
- Data made with the released 1.0.0 was upgraded and its waiting run finished here (`docs/phase-101.md`).
- CI runs the ledger's tests and the crash tests on a real Postgres; the studio itself has not run on one.
- CI runs the fast suite on native Windows (2,026 tests, `docs/phase-56.md`). Nobody has used the studio
  there, and the slow, crash and browser tests don't run there.
- Not run on a network drive.
- New dependency: `pypdf` (pure Python, in the `server` extra).
- Decisions made for you are in ARCHITECTURE.md §12, rows 95-108.
- The security review of the new code was mine, not an independent one (`docs/phase-93.md`). To read
  first: `integrations/webpage.py`, `textfiles.py`, `pdftext.py`, `folders.py`, `steptext.py`, `trystep.py`.
- Until this branch, one test ran the real `claude` program installed on this computer, on its
  owner's login, on every full test run. `tests/conftest.py` now prevents that.

## Known limits

- A long list on a free model with a low limit per minute goes slowly, and a row can still fail after three tries over
  about a minute; the failed rows can be tried again from the list.
- In Ask for changes, steps that repeat per item (`for_each`), work in a repository or change something outside run
  again; the other earlier steps keep their results.
