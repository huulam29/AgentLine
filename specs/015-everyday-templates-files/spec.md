# Feature Specification: Everyday Templates, Files in Start a Run, Results You Can Use

**Feature Branch**: `phase-83-templates-files`

**Created**: 2026-12-23

**Status**: Built under the user's blanket permission of 2026-12-23; for review

**Input**: The template gallery has one template an ordinary person can use, mixed in with six for
developers, and Start a run only takes typed text while people's text lives in files.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Try something useful in two clicks (Priority: P1)

Someone with an AI provider connected and no coding background opens New pipeline, sees an
"Everyday" group with cards that say what they give and what they get, and chooses **Try it with
an example**. The start form opens with a realistic sample filled in.

**Acceptance Scenarios**:

1. **Given** a clean install, **Then** seven templates are in "Everyday", each valid, naming no
   AI tool, and each dry-runs with its own example.
2. **Given** a search for "meeting", **Then** only matching cards show; no match says so.
3. **Given** a start form with labels, help, choices and required questions, **When** a required
   one is empty, **Then** Start says which, in plain words, and nothing starts.
4. **Given** a start from the Chat, a chat app or a schedule that leaves a question out, **Then**
   its default (else an empty value) is used and the prompt still renders.

### User Story 2 - Use the file I already have (Priority: P1)

Someone drops notes.docx on the notes box. Its text appears in the box, with "notes.docx, 412
words" under it. They fix a line and press Start: the AI gets exactly what the box shows.

**Acceptance Scenarios**:

1. **Given** txt, md, csv, tsv, json, html, docx, xlsx or eml, **Then** readable text comes back.
2. **Given** two files, **Then** both texts are in the box, each under a heading with its name.
3. **Given** a PDF, an old .doc, a picture, a password-protected or a broken file, **Then** a
   sentence says what to do instead, and the box is unchanged.
4. **Given** a zip bomb, XML entities, or a file over the limit, **Then** it is refused quickly;
   nothing is written to disk.

### User Story 3 - Take the result with me (Priority: P2)

Tasks show as a table, in Markdown text and in structured results. Save offers Word, Markdown,
plain text, and a spreadsheet file for each table.

## Requirements *(mandatory)*

- **FR-001**: `start.fields` (additive, optional) describes the start form: name -> label, help,
  kind (text, long, choice, number, yes-no, list), choices, required, default, example. It is
  validated with positions; pipelines without it behave as before.
- **FR-002**: `GET /runs/start-info` adds `form` when `start.fields` is set.
- **FR-003**: Every start through `preflight` fills in unanswered form fields.
- **FR-004**: `GET /templates` adds `group`, `title`, `give`, `get` and `example`.
- **FR-005**: `POST /files/text` returns a file's text; name in a header, bytes in the body,
  nothing stored or logged. Limits: 10 MB in, 200,000 characters out, bounded unpacking, no DTDs.
- **FR-006**: `POST /files/docx` turns the page's own Markdown blocks into a .docx.
- **FR-007**: Markdown tables and nested lists render as real elements; no raw HTML anywhere.
- **FR-008**: The Chat can create a pipeline from a template (`use_template`).

## Success Criteria *(mandatory)*

- **SC-001**: All templates pass `tests/test_clean_install.py`.
- **SC-002**: An exported .docx opens with macOS `textutil`.
