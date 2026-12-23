# Phase 94: read PDF files

Approach: Spec Kit (specs/024-read-pdf, written by hand). Lane 1.

- `pdftext.py`: `read_pdf()` runs this same file as a child process that gets the bytes on stdin and an
  environment without keys, parses with `pypdf` and answers JSON. Limits: 300 pages, 200,000
  characters, 30 s (then it is ended), and 1.5 GB of memory where the system can hold a process to it
  (not macOS or Windows; pypdf has its own limits on unpacked data).
- `textfiles.read_file` (Start a run) and `web.read` (up to 10 MB) use it. Run a list still wants a table.
- `pypdf` is in the `server` extra, so it is in the Mac app's bundle. Without it the old sentence stays.
- Seen with a PDF printed by Chrome (German, Vietnamese, Japanese, a table, a list).

## Limits

- No reading of scanned pages. Table columns can run together. A PDF set in columns reads in the
  order the file has its text.
- The Mac bundle wasn't rebuilt in this phase.
