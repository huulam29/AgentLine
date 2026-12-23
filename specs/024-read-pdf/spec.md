# Feature Specification: Read PDF files

**Feature Branch**: `phase-94-pdf`
**Created**: 2026-12-23
**Status**: Built under the user's blanket permission of 2026-12-23; for review

## User scenarios

1. **Add a PDF to Start a run (P1).** Someone drops an offer, a contract or a report on the text box.
   Its text appears in the box to check and edit, as with a Word file.
2. **Read a PDF on the web (P2).** A pipeline that reads web pages is given a link to a PDF and gets
   its text.

Edge cases: a scanned PDF (pictures of pages) has no text and says so; one with a password says so;
a damaged or hostile file ends in a sentence, never in a frozen or crashed engine; a very long one
says how many pages were read.

## Requirements

- **FR-001**: Text comes out page by page, in reading order as the file has it, blank line between pages.
- **FR-002**: At most 300 pages, 200,000 characters and 30 seconds; what was left out is said.
- **FR-003**: A PDF is parsed in a separate process that has no keys in its environment and is ended
  when it takes too long. Nothing is stored.
- **FR-004**: A PDF with (almost) no text says that its pages are pictures; one that needs a password
  says so; a password is never asked for.
- **FR-005**: `web.read` returns the text of a PDF with the same limits, at most 10 MB.
- **FR-006**: Without the PDF library (an install without the `server` extra) the earlier sentence
  stays: copy the text and paste it.

## Success criteria

- A PDF printed from a browser, with accents and a table, reads as sentences.
- Hostile files (endless loops, huge streams, broken structure) leave the engine answering.

## Out of scope

Reading scanned pages (OCR), tables as columns, PDFs in Run a list, PDFs in the Chat.
