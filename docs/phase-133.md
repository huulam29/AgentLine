# Phase 133: versions of a result

Approach: Spec Kit (specs/038-versions), Lane 1.

A run made by Ask for changes or Try again, and the runs it came from, show "Version 1, 2, 3" at the top of the page
with what was asked for and a comparison with the version before. `tryagain.versions`, `GET /api/runs/{id}/versions`,
`RunVersions.tsx` (instead of the button "Compare with the earlier try").

Nothing new is stored: like phase 90, a run is a version of another when its input is that one's plus newer feedback.
When a version in the middle is deleted, the later ones count as changes of the one before it.
