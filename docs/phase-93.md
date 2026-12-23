# Phase 93: review of the Studio work

Approach: Direct. A read-through of the new code that takes files, web pages and text from others,
and an audit of every page (light and dark, desktop and phone).

## Fixed

- `web.read`: addresses that hold an IPv4 address inside an IPv6 one (`::127.0.0.1`, NAT64) are judged
  by the inner address, and old site-local addresses are refused. A feed in UTF-16 gets the same
  "no entities" check. An odd charset no longer fails the page.
- Excel files: one long shared text in many cells could take gigabytes; reading now stops inside the
  row. A list that was cut by its size says so (it was silent).
- Markdown and automatic titles: long runs of spaces, empty lines or unclosed marks took seconds
  (1,500 spaces: 1.9 s, growing with the cube). Tests hold the time.
- Every page has one main heading and its name in the browser tab. Tap targets are at least 32 px on
  phones and touch screens (`styles/touch.css`). Two selects in the editor got names.
- Insights, Lessons and Costs show pipeline and step titles instead of file names and ids.

## Read and found sound

`actions/everyday.py`, `integrations/email.py`, `docxwrite.py`, `steptext.py`, `trystep.py`,
`scratch.py`, `lists.py`, `ledger/runinfo.py`, `ledger/batches.py`, `api/schedules.py`, `api/files.py`,
Markdown links (https only, no HTML from a model reaches the page) and CSV export (no formulas).
This was a review by the same author as the code, not an independent one.

## Left as is

- A web server that sends its headers one byte at a time can hold a `web.read` step until its timeout.
- `email.send` can take its recipient from an AI's answer when the pipeline is written that way; the
  templates and Start from scratch put an approval before it.
