# Agentline vs Claude Code subagents: 5 real spike-log tasks

**Verdict:** on this run the two produced code of about the same quality, in the same time.
- **Tokens:** agentline used about 37% fewer.
- **Quality:** a blind review scored them 148 vs 153 out of 200, with 2 wins each and 1 tie.
- **What the token gap reflects:** mostly the design: each agentline step starts fresh, while Claude Code's manager session kept growing. QA did about the same amount of work on both sides (3–5 turns per task).
- **Where agentline lost quality:** its QA got the same fixed prompt for every task, while Claude Code's manager wrote each QA reviewer a brief for that task. The task 14 brief named exactly the display bug agentline's QA missed.

This is one run of 5 tasks, so treat differences under about 20% as noise.

Rounds 2 and 3 follow below. The files behind every number are in this folder: [DESIGN.md](DESIGN.md) (method), [stats/](stats/) (token counts, test runs, run notes), [blind-review/](blind-review/) (reviews, scores, keys), [pipelines/](pipelines/) (both sides' setups and the round-3 master command), [tokens.py](tokens.py) (the counter).

## The test

Both sides got the same inputs:
- **Repository:** spike-log `main` at `f559c22`, from one local copy.
- **Tasks:** 5 shortlist tasks, word for word.
  - 1 Pause alerts for a set time (S)
  - 11 Turn each rule on or off (S)
  - 14 Thermal rule, which runs every tick (S, ⏱)
  - 16 Disk-full forecast (M)
  - 55 `spike-log doctor` (M)
- **Team:** a manager, 2 developers at a time, 1 QA at a time, at most 2 rework rounds.
- **Role instructions:** identical text for manager, developer and QA.
- **Model and login:** Claude Sonnet 5.5 for every role, on the same Claude Pro login.
- **Tools:** the same per role.
- **Start:** both started in the same second and hit the same usage limit.

How each side runs:
- **Agentline:** a fixed graph: plan, then build ×5 (2 at a time), then QA ×5, then a rework loop. Each step is a new `claude -p` session in its own git worktree.
- **Claude Code:** one `claude -p` session acting as manager, with `dev` and `qa` subagents defined by `--agents`. It made its own worktrees.

How it was measured:
- **Tokens, turns and tool calls:** one script reads both sides' Claude Code transcripts the same way ([tokens.py](tokens.py)).
- **Tests and lint:** I re-ran them on every branch in clean checkouts.
- **Blind review:** a separate agent reviewed each task's two changes labelled X and Y, shuffled per task. The key was stored where it couldn't read it. Unblinded only after scoring.

## Results

| | Agentline | Claude Code subagents |
|---|---|---|
| **Setup** | Config file (repo + AI tool), 6-node pipeline, 3 prompts, 3 schemas, a 20-line join script. First start refused until Claude Code was added. | 1 subagent file + 1 main prompt |
| **Sessions / delegations** | 11 sessions: 1 plan, 5 dev, 5 QA | 1 session + 12 subagent calls: 5 dev, 5 QA, 1 rework dev, 1 re-QA |
| **Working time** | ~19.7 min | ~19.6 min |
| **Usage-limit stops / manual restarts** | 1 / 1 (its 3 retries were used up in seconds) | 1 / 1 (resumed the session) |
| **Model turns** | 94 | 137 |
| **Tool calls** | 88 | 147 |
| **Input tokens (almost all cache reads)** | 5.29 M | 8.39 M |
| **Output tokens** | 61 k | 97 k |
| **Cost at API prices (each side's own report)** | $3.62 | $4.44 |
| **Test runs by the agents** | 17 (12 dev + 5 QA) | 26 |
| **Rework rounds** | 0 | 1 (task 11) |
| **Own QA verdict** | 5/5 PASS | 5/5 PASS |
| **Tests and lint, re-run by me** | 5/5 pass | 5/5 pass |
| **Tests added** | +62 | +59 |
| **Size** | 46 files, +1,107 lines | 49 files, +1,149 lines |
| **All 5 branches merged together** | Conflicts: changelog, decision log, `daemon.py` | Conflicts: changelog, decision log, `test_alerts.py` |

### Blind review, unblinded

Scores are correctness / tests / rules / code quality, each out of 10.

| Task | Agentline | Claude Code | Better |
|---|---|---|---|
| 1 Pause | 8/8/8/8 | 7/7/7/7 | **Agentline**: "until tomorrow" ends at 06:00 by a recorded decision; Claude Code's ends at midnight, so a pause at 23:50 lasts 10 min |
| 11 Rule switches | 8/7/6/7 | 9/9/8/8 | **Claude Code**: tests every rule in the engine and in Settings, and updates the usage guide |
| 14 Thermal ⏱ | 6/7/6/7 | 9/8/8/8 | **Claude Code**: real before/after CPU and memory numbers; agentline's History shows a thermal spike as "2.0 GB" (medium bug) |
| 16 Disk forecast | 8/8/8/7 | 7/7/7/7 | **Agentline**: forecast shown in the alert, menu bar, Live tab and History, and kept across a restart |
| 55 doctor | 8/7/8/8 | 8/8/7/7 | Tie |
| **Total (of 200)** | **148** | **153** | 2 wins each, 1 tie |

**Bugs found by the reviewer:**
- **Agentline:**
  - Medium: thermal values shown in GB or %.
  - Low: a `doctor` test runs a real `xcode-select`.
  - Low: a crash in one `doctor` check ends the command with a traceback.
  - Low: an older Homebrew path is reported as a failure.
  - Low: a cooldown mix-up in the forecast.
- **Claude Code:**
  - Low: the 10-minute "until tomorrow" pause.
  - Low: `launchctl` has no timeout.
  - Low: the forecast appears only in the alert.
  - Minor rule slips: skipped decision numbers, `pause()` in UI tests, an always-true assertion.

## What explains the differences

1. **Fewer tokens in agentline (about −37%).**
   - Each agentline step starts with only its brief, while Claude Code's main session kept growing. That session alone read 3.6 M tokens, more than all of agentline's developers together.
   - QA effort was about equal: agentline's QA took 3–4 turns per task, Claude Code's 3–5. The extra test runs on the Claude Code side came mostly from its developers.
   - *Correction:* an earlier version of this report said agentline's QA was thinner. Comparing the QA transcripts showed it wasn't.
2. **Quality depended on what QA was told, not on how hard it worked.**
   - Claude Code's QA sent task 11 back once and improved its tests.
   - Agentline's QA noticed the weak performance evidence on task 14 but passed it anyway, and missed the GB/% display bug.
   - Claude Code's manager wrote a brief per QA task with the developer's claims and that task's risks (task 14: "level names shown instead of percent or GB in History"). Agentline's QA prompt was the same text for every task and couldn't see its developer's result: `for_each` had no way to pass "this task's" build output.
   - Agentline's fixed graph guarantees a QA step happens. Without per-task context, it can't make that step specific.
3. **Time was a tie.** Both ran two developers at once, and the model's speed set the pace.
4. **Recovery was a tie.** Agentline's promise to resume by itself failed here: it spent its 3 retries within seconds of the usage-limit error and stopped, so it needed the same manual restart as Claude Code.
5. **Setup favours Claude Code by a wide margin.** It took 2 files and no refusal. Agentline needed about 10 files, one start refused for a missing setting, and knowledge of its pipeline format.

## What this does and doesn't show

- **One run, 5 tasks, one model.** Repeat 3 or more times before trusting any gap under about 20%.
- **I designed both setups and I built agentline,** so there is a risk I favoured it. That is why the quality judgement was blind and done by a separate reviewer, and why tokens were counted from transcripts rather than each tool's own report.
- **Not tested:**
  - Mixing models per step, which is agentline's cost lever.
  - Long batches, where Claude Code's growing context should hurt more.
  - Crash recovery mid-task.
  - Approval steps.
  - Running unattended.

## What to change next

- **Agentline:**
  - A usage-limit error should wait for the reset time it states, not spend retries.
  - Rework should re-run only the failed tasks.
  - A QA task should see its own developer's result and per-task checks from the manager (spec 012: `{{each.build}}`, `rerun:`).
- **A fairer second round:**
  - Have agentline's manager write per-task QA checks, as Claude Code's did, and pass each QA its developer's result.
  - Repeat with 10 tasks.
  - Try one run with a cheaper model for QA, to test the model-mixing claim.

Files are in this folder:
- `stats/`: token counts (`al-tokens.json`, `cc-tokens.json`, round 2 `al3-tokens.json`, round 3
  `full-tokens.json`), test and lint results, run notes
- `blind-review/round-1/`, `round-2/`: the full blind reviews, scores, and the keys copied in
  after scoring

---

# Round 2: agentline with the fixes, against round 1's Claude Code run

Run on 2026-12-17 (15:09Z to 17:34Z). Agentline used `main` at d190f02 (phases 74 and 75). The pipeline was
round 1's, with only these changes: `rerun: review.changes` on build and QA, the manager writes QA checks
per task, each developer lists its claims, and each QA task reads its own developer's report
(`{{each.build}}`). Same 5 tasks, same starting commit, same model (Sonnet 5.5), same Claude login.

**Claude Code was not re-run.** Its side is round 1's branches and numbers. The blind reviewer was a new
agent, so round-2 scores can't be compared with round-1 scores, only with each other.

## Results

| | Agentline round 2 | Claude Code (round 1) | Agentline round 1 |
|---|---|---|---|
| **Working time (excluding the limit wait)** | ~31.8 min | ~19.6 min | ~19.7 min |
| **Usage-limit stops / manual restarts** | 1 / **0** (waited 1 h 53 min by itself) | 1 / 1 | 1 / 1 |
| **Model turns** | 122 | 137 | 94 |
| **Tool calls** | 116 | 147 | 88 |
| **Input tokens (almost all cache reads)** | 8.56 M | 8.39 M | 5.29 M |
| **Output tokens** | 92 k | 97 k | 61 k |
| **Cost at API prices (each side's own report)** | $5.00 | $4.44 | $3.62 |
| **Test runs by the agents** | 28 | 26 | 17 |
| **Rework rounds** | 1 (task 55: QA found and reproduced a real bug) | 1 (task 11) | 0 |
| **Tasks kept, not redone, in the rework round** | 4 of 5 (build and QA) | n/a | n/a |
| **Tests and lint, re-run by me** | 5/5 pass | 5/5 pass | 5/5 pass |
| **Test functions added (same count for all three)** | 76 | 56 | 53 |
| **All 5 branches merged together** | Conflicts: changelog, decision log, `daemon.py`, `tui/live.py`, tests | Conflicts | Conflicts |

Where the extra time went: the thermal task's developer ran the 10-minute before/after CPU and memory
measurement the task asks for (build of task 14: 15.6 min vs 3.3 min in round 1).

## Blind review, unblinded

| Task | Agentline r2 (C/T/R/Q) | Claude Code (C/T/R/Q) | Better |
|---|---|---|---|
| 1 Pause | 9/8/7/7 | 9/9/9/8 | **Claude Code**: shows "Paused until 14:30" in the menu and records a decision |
| 11 Rule switches | 9/9/9/7 | 8/7/7/8 | **Agentline**: tests more edge cases (pressure, open spike, failed save, outside edit) |
| 14 Thermal | 9/9/7/7 | 8/8/8/8 | **Agentline**: thermal state on the Live tab, more tests; but a ctypes reader justified by a wrong reason |
| 16 Disk forecast | 8/8/9/8 | 7/9/8/7 | **Agentline** (narrowly): forecast in the menu and Live tab, keeps same-named volumes apart |
| 55 doctor | 9/9/9/8 | 7/7/8/8 | **Agentline**: never creates files, time limits; Claude Code's leaves `-wal`/`-shm` files behind |
| **Total (of 200)** | **165** | **158** | Agentline 4, Claude Code 1 |

Bugs confirmed by the reviewer:
- Claude Code, task 55 (low-medium): `doctor` creates `history.db-wal`/`-shm` on a stopped WAL database.
  Agentline's QA found the same bug in its own first version and sent it back; the fix has a test.
- Agentline, task 16 (low): the History peak of a forecast spike is the least urgent figure.
- Agentline, task 14 (low, docs): its decision entry gives a wrong reason for avoiding PyObjC.
- Agentline, task 55 (low, test only): one test replaces a list that the code had already captured.
- Round 1's thermal "2.0 GB" display bug did not recur: both sides show the level as a word.

## What the fixes did

- **Usage limit (fix A): worked.** The rework build hit the limit at 15:38Z; the step waited until the
  reset and finished at 17:33Z with no restart and no retry used.
- **Rework only what QA sent back (fix B): worked.** 4 of 5 tasks were kept in both build and QA.
- **QA sees its own task (fix C): worked.** QA verified each developer's claims and the manager's checks; it
  reproduced the WAL bug before sending task 55 back.
- **Run review signals (fix D):** not exercised; reviews were off, as in round 1.

New gaps found:
- During the 1 h 53 min wait the run's status was **failed** (`running -> failed` in the log) and the
  journal has no "waiting for the usage limit" entry. A user watching the app would think it broke.

## Reading this honestly

- **Quality:** agentline round 2 scored 7 points higher and won 4 of 5 tasks. The same Claude Code code
  was scored 153 by round 1's reviewer and 158 by this one, so reviewer variance is about 5 points: the
  lead is real but small.
- **Tokens and cost:** round 1's 37% token saving is gone. With deeper QA and real measurements agentline
  used about as many tokens as Claude Code (+2% input, -5% output) and cost 13% more ($5.00 vs $4.44).
  Round 1's saving came mostly from doing less.
- **Time:** agentline took ~12 min longer, mostly the 10-minute thermal measurement.
- **Unattended running:** agentline is now the only side that recovered from the usage limit with no person.
- **Not equal:** Claude Code wasn't re-run, so its side didn't get the prompt improvements that agentline's
  pipeline got (QA checks, developer claims). One run of 5 tasks: treat differences under ~20% as noise.

---

# Round 3: agentline ships the whole shortlist as one pull request

Run on 2026-12-17 (21:03Z to 23:21Z). One instruction to the manager: "Ship this week's shortlist
for spike-log: all 10 features below, together in one pull request", with the 10 features, their
sizes, the per-tick CPU and memory rule (P1) and what is out of bounds. No Claude Code side: this
round tests agentline alone, on the real GitHub repository, ending in a real pull request.

Pipeline: the Team template (manager, 2 developers at a time, QA, rework only what QA sent back)
plus two steps: **integrate** (merge every task branch, resolve conflicts, run the full tests and
lint, write the PR) and **open the PR** (`github.open_pr`, push and open).

## Results

| | |
|---|---|
| **Outcome** | [huulam29/spike-log#29](https://github.com/huulam29/spike-log/pull/29): 10 features, 20 commits, 37 files, +3,525 / −63 |
| **Wall time** | 2 h 17 min, of which 24 min waiting for the usage limit |
| **Cost (API prices)** | $12.89: manager $0.93, developers $7.51, QA $2.85, integrate $1.61 |
| **Sessions / model turns / tool calls** | 33 / 352 / 352 |
| **Tokens** | 30.95 M input (94% cache reads), 292 k output |
| **First pass** | 9 of 10 built; snooze BLOCKED (it needed pause's code, which its branch couldn't have) |
| **QA** | 9 passed first time; thermal sent back (no before/after CPU and memory), fixed in one round |
| **Usage limit** | Hit once; the run waited for the reset and carried on by itself |
| **Interventions** | 1, user-approved: the integrate and QA prompts were changed mid-run so integrate builds tasks blocked on another task's code; the engine was restarted to load them |
| **Tests and lint, re-run locally** | 378 passed, lint passes |
| **GitHub CI on the PR** | First run: 376 of 378 on the macOS runner (a new `?` key-help test read the real Mac's processes, which re-sort on every refresh; an older CPU-measurement test is flaky under load). After one test fix by us (steady test data), all checks pass |

## What it showed

- **Works end to end:** plan → parallel build → QA with per-task checks → rework of one task →
  integrate → a real PR, unattended apart from the one intervention.
- **Gap: tasks can't depend on each other.** Every task starts from `main` at once, so the
  manager's "build snooze on pause's mute code" brief couldn't work. Deferred
  (ARCHITECTURE.md §13, item 5).
- **Found and fixed during the run:** a run's status wasn't refreshed when a step started
  ("Not started" while the manager worked; phase 77) and a run waiting for a usage limit looked
  failed (phase 76).
- **The PR's own testing notes say what wasn't measured:** the combined branch's CPU and memory,
  and clicking the new menus in the real menu bar app.
