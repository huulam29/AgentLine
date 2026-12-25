# Phase 114: the same pipeline open twice

Approach: Direct (a bug fix and wording).

- Saving in the YAML tab silently replaced what was saved elsewhere meanwhile (another tab, the Chat, a text editor).
  `PUT /api/pipelines/{name}/source` takes `base_source` now and answers 409 when the file is newer, like the other saves.
  Without `base_source` it saves as before.
- When a save was refused, the only way on was to lose your own changes. The banner now offers **Save mine** and **Drop
  mine, open the newer one**, in plain words. Save mine also covers edited step instructions.
- Browser test: two tabs, both choices. Instructions in files were tried by hand in two tabs.
