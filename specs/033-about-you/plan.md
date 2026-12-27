# Implementation Plan

- `aboutyou.py`: the file `<home>/about-you.md` (in backups), limits, the section added in `compile.py` before "What to change this time".
- API `GET|PUT /api/about-you`, `POST /api/about-you/add`; Chat action `about_you`.
- Web: `AboutYou.tsx` in Settings > General, the tick in `AskChanges.tsx`.

No change to the pipeline format or the ledger. An exported pipeline doesn't carry the text.
