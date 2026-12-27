# Phase 142: a list's results as Word files

Approach: Direct (Lane 0, score 1/5: only the size of the diff).

A list of 30 letters could be saved only as a spreadsheet. Its page now has the **Save** menu runs have:

- **Excel file, all rows**, as before.
- **Word document, a page each**: every finished result under its row's name, to print or read.
- **A Word file for each**, in a zip: only the text, without the name above it, to send. The files are
  named "01 Offer.docx", so they sort like the rows and never collide.

`GET /api/lists/{id}/results` gives the finished results (redacted, fields in the schema's order); the
page turns them into blocks with the same code as a single run, and `POST /api/files/docx-zip` packs them.
Only rows that are done come along: one that waits for an approval isn't a result yet.
`components/Menu.tsx` holds the keyboard handling that was in `SaveMenu.tsx`.
