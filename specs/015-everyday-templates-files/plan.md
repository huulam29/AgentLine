# Implementation Plan: Everyday Templates, Files in Start a Run, Results You Can Use

**Branch**: `phase-83-templates-files` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Constitution Check

- Durability: no scheduler, ledger or state change. Pass.
- Secrets: file contents go only to the browser that sent them; not logged, not stored. Pass.
- One generic engine: templates are configuration; file reading is stdlib only. Pass.
- Pipeline format: one additive key (`start.fields`); nothing renamed or removed. Pass.
- GUI/Chat parity: `use_template` added; files and saving stay GUI-only (reasons in
  `docs/phase-25.md`). Pass.

## Design

1. `pipeline/spec.py` parses `start.fields` (`FormFieldSpec`); `pipeline/start.py` gives `form`,
   `form_words` (Chat) and `complete_payload` (used by the four `preflight` submits).
2. `templates/<name>/gallery.json` holds card text (group, title, give, get, order); it is not
   copied into the user's pipeline. Samples are the fields' `example` values, so a pipeline keeps
   "Fill in the example" after it is created.
3. `textfiles.py` (stdlib): expat with DTDs refused, bounded unzip, one reader per type.
   `docxwrite.py`: a minimal .docx from blocks. `api/files.py` exposes both.
4. Web: `StartForm` + `LongText` (reusable), `lib/files.ts`, `lib/table.ts`, `lib/exports.ts`,
   tables and nested lists in `lib/markdown.ts`, a Save menu, gallery groups and search.
5. Demo studio: canned answers per template (`demo/studio/examples.py`).

## Risks

- PDF: text order and font encodings can't be trusted without a real PDF library, so PDFs are
  refused with a sentence instead of giving scrambled text.
- Counts in feedback-themes come from the model: the template says they are approximate.
