# Phase 102: pipelines that start each other

Approach: Direct (a guard in one function, found as a known limit of phase 95).

`folders.circles`: pipelines of which each saves into the folder the next one watches would run without end.
The loop checks whenever pipelines change, so it also covers files edited by hand. The pipelines of a circle
don't start; the page names them and says to change one folder. Files wait meanwhile. A paused pipeline
breaks a circle. A folder built from a run's own values (`{{payload.x}}`) can't be known beforehand; there
the monthly budget and the limit of three runs at a time hold.
