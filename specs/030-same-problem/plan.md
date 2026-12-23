# Implementation Plan

- `issues.py`: `group_of(rec)`: a short key from title, summary and open/closed. `IssueStore.update(..., same=True)` changes
  every issue of the group under one lock.
- `GET /api/issues`: each issue carries `group`; `counts.problems` is the number of open groups. `PATCH` takes `same`.
- Web: `lib/problems.ts` (`problemRows`), `Problems.tsx`, badges from `counts.problems`.
- Chat: `same` on the `issue` action; LIVE STATE lists rows with `x N`.
- `Home.tsx`: search over title, name and description.

No change to stored files: older ones group as they are.
