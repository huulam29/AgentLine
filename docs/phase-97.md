# Phase 97: review of the day's pages, and faster lists of pipelines

Approach: Direct (Lane 0: no contract changes). Built under the user's blanket permission of 2026-12-23;
for review.

- **Audit.** Every page, both themes, 1280 and 375 px wide (24 routes): names, labels, headings, contrast,
  sideways scrolling, page errors. Found and fixed: the "Last run" link on a card and the run links in
  Compare were too small to tap on a phone.
- **Parsed YAML is remembered** (`pipeline/yamlcache.py`), keyed by the file's exact text; each caller gets
  its own copy. Pipelines, schedules and folders were parsed again on each refresh of Today and Pipelines.
  With 40 pipelines on this Mac, after the first load: `/api/pipelines` 335 -> 37 ms, `/api/schedules`
  165 -> 17 ms, `/api/watches` 165 -> 17 ms.
- **Mac app.** Built from this branch in a scratch checkout (the builds in `macos/build` are untouched): the
  bundled engine reads a PDF through its helper process and serves the studio from an empty data folder;
  59 Swift tests pass; the app signs. macOS now shows a reason when it asks to let Agentline read
  Documents, Downloads, Desktop or a drive. Not done: opening the built app and answering that question.
