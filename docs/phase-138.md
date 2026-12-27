# Phase 138: one run per file

Approach: Direct (Lane 0, score 1/5: only the size of the diff).

**Run a list** took one spreadsheet. Dropping ten letters used the first and ignored the rest. Now
several files, or one file that isn't a table, become rows: the columns **File** and **Text**.

- The page reads the files one after another through the existing `/api/files/text` and
  `/api/files/picture`; nothing is stored before Start. Leaving the page stops the reading.
- One `.xlsx`, `.ods`, `.csv`, `.tsv`, `.txt` or `.md` file still holds the rows itself. Several
  spreadsheets are one run each.
- `tables.match` gives the column Text of such a list to the pipeline's main question. The choice
  can be changed on the page, like every other.
- A dropped folder is opened into its files (`lib/drop.ts`), in the order of their names and without hidden
  files; also on a text box of Start a run.
- Limits: 200 files, 50,000 characters each (a row's cell), 2,000,000 together. A file over a limit
  is named with the reason, never cut without saying so.
- **Run it once for each file** appears in Start a run once a box holds several files. It takes the
  files as they were read (not edits made in the box) and the other answers along, in memory only.
- Photos are a model call each, and the page says who read them.

Not covered: the Chat can't start a list from files (its attachments are pictures only).
Checked with a stand-in AI, not a real one.
