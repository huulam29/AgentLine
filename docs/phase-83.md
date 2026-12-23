# Phase 83: everyday templates, files in Start a run, tables in results

Approach: Spec Kit (`specs/015-everyday-templates-files`), Lane 1. The user's approval of spec
and plan was waived for this work ("don't ask me to approve anything").

## What changed

- **Start forms** (`pipeline/spec.py`, `start.py`): `start.fields` describes the Start a run form.
  Additive and validated; pipelines without it behave as before.

  ```yaml
  start:
    fields:
      notes: { label: Your notes, help: "Paste them as they are.", kind: long, required: true, example: "..." }
      tone: { kind: choice, choices: [Friendly, Formal], default: Friendly }
  ```

  Kinds: `text`, `long`, `choice`, `number`, `yes-no`, `list`. `GET /api/pipelines/{name}/start`
  gives them as `form`. Every way to start a run fills unanswered fields with their default or a
  blank (`preflight._payload`), so a prompt never meets a missing field. With `input: text` the
  only field is `text`. `feedback` is reserved for Try again.
- **Templates**: `meeting-notes`, `reply-drafter`, `weekly-update`, `content-review`,
  `compare-options`, `feedback-themes`. All name no harness, have an `output_schema`, a budget, a
  gate and `{{#payload.feedback?}}`. `gallery.json` in every template folder holds the group,
  order and give/get lines (not copied into a new pipeline).
- **Files** (`textfiles.py`, `api/files.py`): `POST /api/files/text` takes the raw bytes and an
  `X-File-Name` header (kept out of the URL so names don't reach access logs) and answers
  `{name, text, words, notes}`. Nothing is written to disk or kept.
- **Results** (`lib/table.ts`, `lib/exports.ts`, `components/SaveMenu.tsx`): lists of flat objects
  are tables, in the order the step's schema declares. `POST /api/files/docx` writes the Word file
  from blocks (`docxwrite.py`).
- **Markdown** (`lib/markdown.ts`): real nested lists and tables. Still an AST rendered as React
  elements, never inner HTML.
- **Chat**: `use_template` (template, optional name, optional example).
- **Start a run** from `#/runs/new` is held by `App.tsx` (`StartRunHost`): the run list, which held
  it before, starts folded on a phone, so the dialog never opened there.
- **Demo studio** (`demo/studio/examples.py`): runs of every everyday template with answers that
  fit their inputs.

## Reuse

`startForm(info)` (`lib/startForm.ts`) gives the fields and first values of any pipeline's form,
`<StartForm fields values onChange />` (`components/StartRun.tsx`) shows them, `unanswered()` checks
the required ones and `payloadFrom()` makes the payload.

## Decisions

- **No PDF.** Text extraction with the standard library alone isn't dependable (fonts, encodings,
  scans), and silently wrong text is worse than a sentence that says to paste it.
- **The text goes in the box**, not behind it: people see and can edit exactly what the AI gets.
- **feedback-themes is one AI call, not `for_each`**: a call per comment costs more and can't see
  themes across comments. Its counts are the AI's and the gate says to treat them so.
- **Limits**: 10 MB a file, 200,000 characters out, 40 MB unpacked, 5 sheets of 2,000 rows and 50
  columns, hidden sheets skipped (with a note). XML with a DTD is refused.
- **CSV cells that a spreadsheet would run as a formula** get a leading apostrophe: results can
  quote text from strangers.
- Samples live in `example` on each field, so they stay available after the pipeline is made.

## Tests

`tests/test_textfiles.py`, `tests/api/test_files.py` (hostile files; on macOS `textutil` opens the
Word file), `tests/pipeline/test_start_fields.py`, `tests/test_clean_install.py`,
`tests/demo/test_studio_demo.py` (each example's answer passes its step's schema), vitest for
every new `lib/` file.

## Not done / limits

- The prompts haven't been run against a real model: tests and the demo use stand-in answers.
- Exports were opened with `textutil` only, not with Word, Excel or Google Docs. Test documents
  come from our own writers, not from real Office files.
- Images, comments, footnotes and tracked changes in a Word file are not read as such.
- The editor lists a start form's questions but doesn't edit them: use the Chat or the YAML tab.
- On a phone, a finished run's Result sits in the **Run details** panel, which starts folded.
