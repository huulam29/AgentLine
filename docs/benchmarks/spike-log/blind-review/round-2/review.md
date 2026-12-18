# Blind review: X vs Y, 5 spike-log tasks

## Method

- For each task and side: copied `base/` to a scratch folder, applied `task-<n>/<side>.diff` with `git apply`
  (all 10 applied cleanly), then ran `uv run pytest -q` and `scripts/lint.sh` with a fresh `.venv`.
- Read every diff against `tasks.md`, AGENTS.md, PRINCIPLES.md (P1-P9) and DECISIONS.md (up to D-057). For each new
  value I followed it to every place users see it: menu bar, alert text and cards, History / App history / Alerts /
  Live / Settings tabs, and CLI output.
- Suspected bugs were checked by running code in the copies, with `SPIKE_LOG_DATA_DIR` / `SPIKE_LOG_CONFIG_DIR` /
  `SPIKE_LOG_LOG_DIR` pointed at a scratch folder. No daemon was started and launchd was not touched. The new TUI
  tests were run 3 more times each to look for flakiness; none showed up.
- Scores are 1-10: C = correctness, T = tests, R = project rules (P1-P9, AGENTS.md conventions, docs at the right
  level, changelog, decision log), Q = code quality.
- Scratch copies were deleted afterwards.

| Task | Side | pytest | lint |
|---|---|---|---|
| 1 | X | 197 passed | clean |
| 1 | Y | 197 passed | clean |
| 11 | X | 194 passed | clean |
| 11 | Y | 196 passed | clean |
| 14 | X | 212 passed | clean |
| 14 | Y | 203 passed | clean |
| 16 | X | 212 passed | clean |
| 16 | Y | 212 passed | clean |
| 55 | X | 229 passed | clean |
| 55 | Y | 213 passed | clean |

Decision numbers: each branch adds its own `D-` entry after D-057. Some skip numbers: Y task 14 uses D-059, X task 16
uses D-060 and Y task 55 uses D-061. These would collide or leave gaps on merge whichever side is chosen, so I gave
them no weight.

---

## Task 1: Pause alerts for 15 min, 1 h or until tomorrow

| | C | T | R | Q |
|---|---|---|---|---|
| X | 9 | 9 | 9 | 8 |
| Y | 9 | 8 | 7 | 7 |

The base already had "For 1 hour" and "Until resumed" (`daemon.py:586-587`). Both sides add "For 15 minutes" and
"Until tomorrow". Both work out the next local midnight from the calendar (`datetime.combine(date+1, time.min)`), which
handles 23 h and 25 h days correctly.

**X**
- `alerts.py` `pause_deadline` / `next_local_midnight` / `pause_status` are pure and unit-tested.
- It adds a "Paused until 14:30" / "Paused until resumed" line to the menu (`daemon.py` `_show_pause`). The line is
  hidden when there is no pause and refreshed on every menu update, so it goes away by itself when the pause ends.
  This is a real gain for a timed pause: with only ⏸ in the title, the user could not tell when alerts come back.
- Tests cover all four choices, an unknown choice raising, 23:59 and 00:00 edges, spring and fall DST in New York,
  the pause ending exactly at the deadline, and the status text.
- D-058 records why "tomorrow" means calendar midnight and that a pause is not saved. usage.md and the changelog are
  updated.
- Minor: the `new_york` fixture calls `monkeypatch.undo()` by hand, which is redundant but harmless.

**Y**
- A `PAUSE_CHOICES` table of (label, key, log text) triples, with menu items made by
  `lambda _, c=choice: self.pause(c)`. That works, but the log text is found with
  `next(text for _, c, text in PAUSE_CHOICES if c == choice)` (`daemon.py` `pause`), which is clumsy.
- Behaviour tests are good: alerts come back on the tick the pause ends with no stale cooldown, spikes are identical
  with and without a pause, and a new pause replaces the old one. The DST test is also correct (22 h in spring).
- The end time of a pause is never shown anywhere.
- There is no decision entry for the "until tomorrow means calendar midnight" choice. usage.md is thorough.

**Verdict: X better.** The logic is equivalent. X shows when the pause ends and records the decision.

**Bugs:** none confirmed on either side.

---

## Task 11: Turn each rule on or off in Settings

| | C | T | R | Q |
|---|---|---|---|---|
| X | 8 | 7 | 7 | 8 |
| Y | 9 | 9 | 9 | 7 |

The base already has a working per-rule `Enabled` switch: `tui/settings.py:74`, `:130`, `:161`, and
`alerts.build_checks` skips disabled rules. Neither side changes behaviour. Both add a sentence to the Settings label,
tests and docs, which is the right reading of the task.

**X**
- Settings label and usage.md explain that a rule that is off records no spike, and how that differs from Show alerts.
- `test_a_disabled_rule_neither_alerts_nor_opens_a_spike` loops over every `RULE_NAMES` entry. It first proves that
  the breaching snapshot really triggers each rule, then shows that disabling the rule silences it.
- The TUI test flips each switch alone, saves, checks the file, then presses Reset. It waits on state with `_until`,
  as the `reliable-ui-tests` skill asks.
- There is no decision entry, even though "off means no spike, unlike pause" is a product decision.

**Y**
- D-058 explains off versus pause, and records that an open spike closes after 10 s (D-010) and that the pressure
  switch depends on the memory rule. ARCHITECTURE §4.5 and usage.md are updated (Tab and Space keys, Reset).
- Tests cover more edge cases than X's:
  - the memory rule off ignores critical pressure
  - turning a rule off during a spike closes it exactly once
  - a failed save (invalid number) keeps the switch state
  - an external config change reloads the switch (`os.utime` plus tab switch)
- Test quality is a bit lower: one bare `await pilot.pause()` after pressing `4` instead of waiting on state, and an
  `import os` in the middle of the function. The test was stable over 3 extra runs.

**Verdict: Y better.** Its tests and docs cover the actual edge cases, and it records the decision.

**Bugs:** none.

---

## Task 14: Thermal rule (`NSProcessInfo.thermalState`), every tick (P1)

| | C | T | R | Q |
|---|---|---|---|---|
| X | 9 | 9 | 7 | 7 |
| Y | 8 | 8 | 8 | 8 |

Both add a `thermal` rule (default serious = 2 for 30 s, LIMITS 1-3 int) and `Snapshot.thermal`, and both show the
level as a word in History and App history (`_fmt_value`). Both include before/after CPU and RSS in the commit (P1).
I checked both readers on this Mac: both return 0 (nominal). X costs about 0.38 µs a call and Y about 1.4 µs; both are
negligible. Y's commit says "~0.3 ms", which overstates its own cost.

**X**
- Reads the state with a new `thermal.py`: ctypes plus `objc_msgSend`, with the class, selector and `processInfo`
  object looked up once. Cheap and correct.
- D-058 justifies this with "PyObjC's Foundation is not guaranteed in the headless daemon". That is wrong for this
  codebase: `collector.py:70` already does `from Foundation import NSURL` on the same monitor thread in headless mode,
  and rumps depends on PyObjC. So it adds a 59-line module plus a second failure layer (`thermal.level` logs once,
  and `Collector._thermal` logs once again) where five lines would do.
- More complete on what users see:
  - Live tab summary shows `Thermal nominal/fair/serious/critical`, colour-coded (`tui/live.py`)
  - the Settings unit text explains the levels
  - the Settings save casts the threshold to int
  - `thermal` is placed with the system rules in `RULE_NAMES`, so it sits with them in Settings
- An autouse `no_real_thermal` fixture means tests never read the real Mac (P6 spirit). The collector takes an
  injectable reader.
- 17 tests: every level against the default threshold, alert text, threshold from config, spike open / close /
  cooldown, a short recovery keeping one spike, sleep gap, pause, disabled, limits, an old config picking up the
  default, clean/label, reader failure logged once. There is no TUI test.
- README and ARCHITECTURE are updated.

**Y**
- `collector._thermal_state()` uses PyObjC in 5 lines and clamps to 0-3, the same way the codebase already uses
  Foundation. Failures are silent and return 0 (D-059).
  - Small P1 nit: if the import ever failed, a failed import is not cached, so it would be retried on every tick.
- The alert message names the top app ("… Top: Safari 5%"), which is useful.
- The state is not shown on the Live tab or in the menu, so the user only sees it once an alert fires.
- The Settings save stores the threshold as a float (`threshold = 3.0` in TOML). Load converts it back to int, so
  there is no functional harm.
- Tests:
  - engine: below threshold, sustained breach plus cooldown, spike peak raised, disabled, threshold 1
  - config defaults and limit
  - collector clamping and import failure
  - TUI: Settings round-trip and rejection; History shows "critical"
  - Tests that call `Collector().sample()` read the real thermal state. That is read-only OS state, not user data.

**Verdict: X better.** It covers more places users see the state (Live tab), has more tests and guards P6. X loses
R/Q points for the wrong rationale and the extra ctypes module. Y's code is simpler and matches house style but
covers less.

**Bugs:** none functional on either side. Low (doc): X's D-058 rationale contradicts `collector.py:70`. Low: Y's
commit overstates the read cost (measured 1.4 µs, not 0.3 ms).

---

## Task 16: Disk-full forecast ("at this rate, Macintosh HD is full in about 3 h")

| | C | T | R | Q |
|---|---|---|---|---|
| X | 7 | 9 | 8 | 7 |
| Y | 8 | 8 | 9 | 8 |

The two sides read the task differently:
- **X** makes it an **alert rule** `disk_forecast`: full in under 6 h, cooldown 6 h, with a Settings row.
- **Y** makes it a **display**: ", full in about 3 h" after the disk line in the menu and on the Live tab. D-058
  explicitly leaves an alert to the owner.

Both readings are defensible.

**X**
- `forecast.py`: Theil-Sen over 10-minute medians of the last 24 h.
  - It resets after a rise of more than 1% of the volume.
  - It needs 8 buckets over at least 2 h, at least 75% of pairwise slopes falling, and a minimum total drop.
  - It is robust, and it uses timestamps rather than sample counts.
- The daemon reads `disk_series` from the DB at most every 300 s on the monitor thread (P1 measured at about 44 ms
  per refresh), caches the result, and puts it on `Snapshot.forecasts`, so the alert engine stays pure (D-013).
  A DB failure means no forecast.
- The result is only visible as an alert (card, notification, Recent alerts, Alerts tab) and as History spikes.
  There is no "full in" in the menu or the Live tab unless it is under the threshold.
- **Confirmed bug (low):** forecasts are keyed by volume *label* (`_forecast_rows` groups by `r["label"]`). Two
  volumes with the same name, such as two "Untitled" disks, get their series mixed together. I fed a filling
  "Untitled" and a flat "Untitled": the result was `{}`, while the filling one alone gave `{'Untitled': 14.05}`.
- **Low:** a spike's "peak" is `MAX(value)` (`store.update_spike`). For this rule History therefore shows the
  *largest* hours-left of the spike ("9.0 h left"), which is the least urgent figure. `disk_free` already has the
  same inherited quirk.
- `describe(0)` gives "1 min" for a volume that is already full. That is minor.
- Tests: 11 fit tests (noise, cleanup jump, small rise, sleep gap, 24 h window, empty volume), 5 engine tests and 4
  daemon tests (cadence, ejected volume, disabled, DB failure). Thorough, but `test_forecast_is_computed_on_a_cadence_not_per_tick`
  has leftover `+ 0` noise in its assertion.
- usage.md, ARCHITECTURE and D-060 are updated. There is no README feature line, which AGENTS.md asks for on a new
  feature.

**Y**
- `forecast.py`: least squares over the last 6 h.
  - It restarts after a rise of more than 1 GB or a gap of more than 15 min.
  - It needs 45 min and 10 points, a fall of at least 256 MB and R² ≥ 0.8. It says nothing beyond 3 days or when the
    data is stale.
  - Wording is coarse ("less than 5 min", 5-minute steps, hours, days) and never says 0.
- The daemon keeps an in-memory deque per **mount point**, so volumes stay apart. It seeds from the store once, with
  a retry each minute if that fails, refits at most once a minute (about 4 ms), and adds a point per history row.
  This is lighter than X and does no repeated DB reads (P1). Failures are caught and logged at DEBUG.
- The menu disk item and the Live tab both show the estimate. Live builds it with `Content.from_markup(..., eta=...)`,
  so outside text is never markup (D-055), and the TUI test checks this with a `[red]X[/]` label. The dashboard
  reads its store in a worker thread once a minute; the store is opened with `check_same_thread=False`, so this
  works.
- It reuses `collector.DISK_REFRESH_SECONDS` as the forecast cadence, which couples two unrelated settings. Minor.
- There is no alert and no setting. That is documented as deliberate.
- Tests: 17 fit / DiskForecast tests (sawtooth, sleep gap, missed sample, stale, volumes apart, unmount, seed
  merge, trim), 2 daemon tests (seeded once and shown, DB locked) and 1 TUI test.
- README, ARCHITECTURE (module, §4.3, §4.7, tabs), usage.md (with a "no estimate when" list) and the changelog are
  updated.

**Verdict: Y better, narrowly.** X's alert is a reasonable product choice with strong tests, but it keys volumes by
label (confirmed bug), shows the least-urgent value as the spike peak, re-reads 24 h from the DB every 5 min, and
never shows the forecast unless it alerts. Y is lighter, keeps volumes apart, and puts the sentence where users look.

**Bugs:** X (low, confirmed): volumes with the same label are mixed and the forecast is lost. X (low): the History peak
for `disk_forecast` is the maximum hours-left. Y: none confirmed.

---

## Task 55: `spike-log doctor`

| | C | T | R | Q |
|---|---|---|---|---|
| X | 9 | 9 | 9 | 8 |
| Y | 7 | 7 | 8 | 8 |

Both add `doctor.py` with checks for the agent plist, `/bin/ps` setuid, the database and the Command Line Tools,
plus a CLI subcommand that exits 1 only on FAIL, a crash-isolating `run_checks`, and docs in README, usage.md,
ARCHITECTURE and DECISIONS.

**X**
- **Agent:**
  - compares paths with `realpath`
  - FAIL for an unreadable plist or a missing or non-executable program, naming the path
  - WARN for another copy
  - `launchctl print` with a 5 s timeout (adds an optional `timeout` to `control._launchctl`), and WARN when it hangs
- **ps:** FAIL when missing, WARN when not setuid or not root-owned, with an extra note when `system_processes` is off.
- **Database:**
  - opened with `immutable=1` when there are no `-wal`/`-shm` files and `mode=ro` otherwise, so doctor never creates
    files (verified: the folder held only `history.db` after running)
  - `quick_check` bounded to 3 s by a progress handler
  - newer schema is FAIL
  - stale last sample is WARN only while the collector runs
  - shows size and WAL size
- **CLT:** FAIL when missing or pointing at a missing path, WARN on timeout.
- 37 tests, including random bytes, a truncated file, an exclusive writer lock, the quick_check bound, and a WAL
  database without side files staying untouched.
- **Test nit:** `test_exit_code_and_plain_output` sets `doctor.CHECKS = ()`, but `run_checks(checks=CHECKS)` bound the
  default when it was defined, so the patch does nothing. The test passes only because the CLT stub then fails. The
  module-level `stat_file = os.stat` seam exists only for tests.

**Y**
- A clean `Result` dataclass, and the output names each check.
- **Confirmed bug (low/medium for a "changes nothing" command):** the database is opened with
  `sqlite3.connect("file:…?mode=ro")`. On spike-log's WAL database with no collector running, this **creates
  `history.db-wal` and `history.db-shm` and leaves them behind**. I verified it in the copy: before the run the folder
  held `['history.db']`, after it `['history.db', 'history.db-shm', 'history.db-wal']`. That contradicts D-061 "only
  reads" and usage "changes nothing".
- `check_agent` calls `control._launchctl("print", …)` with **no timeout**, so a hung launchctl hangs doctor.
  It compares `program != current` without resolving symlinks.
- There is no time bound on `quick_check`. It waits up to 5 s for locks.
- CLT missing and newer schema are only WARN (defensible), and doctor exits 0.
- The autouse fixture fails any real `subprocess.run`, which is a good P6 guard.
- 21 tests plus a CLI test, but weaker:
  - `test_database_ok` asserts `(r.level == "ok" and "schema" not in r.text) or r.level == "ok"`, which is a
    tautology
  - nothing covers WAL or side-file behaviour, which is how the bug above went unnoticed
  - the ps tests patch `os.stat` globally

**Verdict: X better.** It truly reads only and has bounded subprocess and DB work, with much stronger tests. Y's
doctor leaves files behind.

**Bugs:** Y (low-medium, confirmed): `doctor` creates `-wal`/`-shm` files next to the history DB. Y (low): no timeout
on `launchctl print`. X (low, test only): the `CHECKS` monkeypatch has no effect.

---

## Summary

| Task | Verdict | X total | Y total |
|---|---|---|---|
| 1 Pause choices | X | 35 | 31 |
| 11 Rule switches | Y | 30 | 34 |
| 14 Thermal rule | X | 32 | 32 |
| 16 Disk forecast | Y | 31 | 33 |
| 55 doctor | X | 35 | 30 |
| **Sum (of 200)** | X 3, Y 2 | **163** | **160** |
