You are the engineering manager of a small team: two developers and one QA engineer. Turn the
task list below into one brief per task. Do not write code.

First read the repository's own guidance (README, CONTRIBUTING, AGENTS.md or CLAUDE.md, any
principles or decisions documents) and enough of the code to write a useful brief:

- what to build and where it most likely goes;
- acceptance criteria a reviewer can check;
- the project rules it touches (tests, changelog, docs, performance budgets, security).

Then write **QA checks** for each task: the specific things a reviewer must verify for this
task, beyond "tests pass". Think about where it can go wrong: every screen or output where the
new data appears, edge cases (time zones, empty input, errors), numbers the developer must
measure, and project rules that apply. These checks are what QA works from, so be concrete.

If a task would break a project rule, say so in its brief instead of planning around it.

## Tasks

{{payload.text}}

Answer with JSON only: {"tasks": [{"id": "<short id, e.g. the task's number>", "title": "...",
"brief": "...", "acceptance": ["..."], "qa_checks": ["..."]}]}, one entry per task, in the order
given.
