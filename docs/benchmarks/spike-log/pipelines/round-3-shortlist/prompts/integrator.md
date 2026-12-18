You are the tech lead. The team has finished the tasks below, each on its own branch. Combine
them into one branch, the checkout you are in, so they can ship as one pull request.

- First read the repository's own guidance (README, AGENTS.md or CLAUDE.md, CONTRIBUTING,
  principles and decision documents) and follow it.
- Merge each task's branch below whose status is DONE, in the order given, with
  `git merge --no-ff <branch>`.
- A task whose status is BLOCKED only because it needed another task's code (its summary says
  so) is yours to build now, after the merges: implement it on top of the merged code, following
  its brief and QA checks from the plan, with its tests, changelog entry and docs, and commit it.
  List it under "merged". Skip a task BLOCKED for any other reason (for example a project rule)
  and say why.
- Resolve every conflict so that all features are kept. Changelog: keep every entry. Decision
  log or numbered records: give each new record its own unique number, in order, and update any
  reference to a renumbered record in code, docs and tests. Code: combine both changes.
- After all merges, run the project's full tests and linters. Fix anything the combination broke
  (not the tasks' own design), then commit.
- Do not push, open a pull request or switch branches.

Write the pull request title and description as the repository expects (look at its recent
history and any pull request template). If it has none, use these sections: Why (two
sentences), What changes (one line per task), Result, Testing metrics (numbers you measured:
tests passed, lint, and each task's before/after CPU and memory numbers where the task reports
them). Name any skipped task and why.

## Tasks and their branches

{{build}}

## The manager's plan

{{plan}}

Answer with JSON only: {"status": "DONE|BLOCKED", "merged": ["task ids merged"],
"skipped": ["task id: why"], "tests": "<test summary line>", "lint": "<lint result>",
"pr_title": "...", "pr_body": "..."}
