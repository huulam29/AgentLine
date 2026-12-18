# Blind review: spike-log, 5 tasks, changes X and Y

Method: I read `base/` (AGENTS.md, PRINCIPLES.md, DECISIONS.md and the code each change touches) and
every diff and commit message. I applied each diff to its own copy of `base`, then ran `uv run pytest -q`
and `scripts/lint.sh`. All ten copies passed both: 1-X 199, 1-Y 197, 11-X 194, 11-Y 195, 14-X 200,
14-Y 203, 16-X 220, 16-Y 212, 55-X 208, 55-Y 213 tests. I checked suspected bugs by running the code.
The app was never run, and I deleted the copies when I was done.

Scores are 1 to 10: C = correctness, T = tests, R = rules, Q = quality.

---

## Task 1: Pause alerts for 15 min, 1 h or until tomorrow

| | C | T | R | Q |
|---|---|---|---|---|
| X | 8 | 8 | 8 | 8 |
| Y | 7 | 7 | 7 | 7 |

**X** adds a pure `pause.pause_deadline` in a new `pause.py` (X.diff pause.py:22-37). The menu is built
from one `CHOICES` table and wired through one `set_pause` handler with `functools.partial`
(daemon.py:587-588, 657-663). "Until tomorrow" means the next 06:00, computed from the local calendar.
D-058 explains the choice: next midnight would give someone pausing at 23:50 only 10 minutes. The tests
pass an explicit `tzinfo`, so they never change the process time zone, and they cover before and after
06:00, exactly 06:00 and both DST transitions (test_pause.py:25-46). Weak points: the menu wiring has no
test, and `pause.py` is the only module without a one-line docstring.

**Y** puts `pause_deadline`, `next_local_midnight` and `pause_status` in alerts.py (Y.diff alerts.py:18-40).
It adds a "Paused until HH:MM" menu line, updated on each tick on the main thread
(daemon.py:636-670): a useful extra. "Until tomorrow" is the next midnight, so a pause at 23:50 lasts
10 minutes. Y adds four near-identical one-line callbacks. The tests change `TZ` and call `time.tzset()`
through a hand-rolled fixture that calls `monkeypatch.undo()` itself, and they import inside each
function (test_alerts.py:130-196). This works but is clumsy.

**Verdict: X better.** Its until-tomorrow rule is better reasoned (D-058). Its pure function is easier to
test, and the tests need no global time-zone change (test_pause.py:9-13). Its menu code is table-driven
rather than five copies. Y's status line is a real plus, but it doesn't make up for a "tomorrow" that can
mean 10 minutes from now.

Bugs: Y, low: until tomorrow at 23:50 pauses for only 10 minutes (alerts.py `next_local_midnight`).

---

## Task 11: Turn each rule on or off in Settings

The starting commit already had a working Enabled switch per rule: it is saved, reset, and honoured by
`build_checks`. Both teams noticed this and added to it rather than rebuilding it.

| | C | T | R | Q |
|---|---|---|---|---|
| X | 9 | 9 | 8 | 8 |
| Y | 8 | 7 | 6 | 7 |

**X** makes the Settings wording say what "off" means (settings.py:66-68) and documents it in usage.md
and CHANGELOG. It adds two strong tests:
- For every rule in `RULE_NAMES`, the rule alerts or opens a spike when on, and does neither when off
  (test_alerts.py:128-146).
- In the TUI, each switch is turned off in turn, saved, checked in the file (exactly one
  `enabled = false`), and reset to the defaults, waiting on state each time (test_tui.py:812-843).

**Y** greys out a rule's threshold, For (s) and Cooldown inputs while its switch is off, on compose,
on `Switch.Changed` and on reset (settings.py:75-78, 110-118, 176). This is a visible improvement. Its
tests:
- A TUI round trip that also checks the greying (test_tui.py:812-834).
- An engine test showing that switching a rule off closes an open spike (test_alerts.py:136-150).
- A near-trivial check that every rule has a label and a unit.

usage.md was not updated for the new greyed-out behaviour, and the CHANGELOG line has no final period.

**Verdict: X better.** X's tests cover every rule in both the engine and the UI. Y covers only `cpu`, so a
regression in any other rule's switch would still pass. X also documents what "off" means in the user
guide, as P8 requires. Y's greying is a good UX touch but ships without the usage.md update.

Bugs: none in either.

---

## Task 14 ⏱: Thermal rule from `NSProcessInfo.thermalState`

| | C | T | R | Q |
|---|---|---|---|---|
| X | 6 | 7 | 6 | 7 |
| Y | 9 | 8 | 8 | 8 |

**X** adds a `thermal.py` reader, a `Snapshot.thermal` field, the rule and its limit
(`alerts.thermal.threshold` 1-3, int), and an autouse fixture that stops tests from reading the real
thermal state (conftest.py). Its reader tests fake `Foundation` well (test_thermal.py).
- **Bug:** History and App history were not taught about the new rule. A thermal spike shows its peak
  as "2.0 GB" in History (`_fmt_value` falls through) and "2%" in App history. I confirmed this by
  calling `HistoryView._fmt_value('thermal', 2)`.
- D-058 says "the state is not stored", but each spike stores it as its peak.
- The P1 numbers are a microbenchmark (1.4 µs per read, plus bare-process RSS on import). They are not
  before/after CPU and memory of the collector, which is what P1 asks for.

**Y** puts the reader in collector.py (`_thermal_state`, clamped) and adds the rule with a 15-min
cooldown, the limit and labels. History and App history show the level's name.
- Tests: engine tests for duration, cooldown, spike open, peak update and close, threshold 1 and off;
  a reader failure; clamping; the sample carrying the state; a config limit round trip; a Settings
  round trip; a History label.
- P1: the headless daemon at `live_interval=1` for 240 s, before and after. CPU went 0.60% → 0.54%,
  RSS 28.6 → 27.2 MB, footprint 37 → 37 MB. This is credible and in the right form. Its "~0.3 ms per
  read" doesn't match X's 1.4 µs, but either is negligible.
- Weak points: the two TUI tests use `pilot.pause()` instead of waiting for the asserted state (D-041),
  and the decision is numbered D-059 although the next free number is D-058.

**Verdict: Y better.** Y shows the thermal level correctly everywhere a spike appears (history.py:309,
app_history.py:156). X shows "2.0 GB". Y's P1 measurement is the before/after daemon run the principle
asks for; X's is a microbenchmark. Y also tests more: the collector, config and UI, not just the engine.

Bugs:
- X, medium: wrong unit for thermal spikes in History ("2.0 GB") and App history ("2%").
- X, low: D-058 says the state is not stored, which is wrong.

---

## Task 16: Disk-full forecast

| | C | T | R | Q |
|---|---|---|---|---|
| X | 8 | 8 | 8 | 7 |
| Y | 7 | 7 | 7 | 7 |

**X** keeps an in-memory `Trend` of the last hour per volume, fed only when the disk list refreshes (once
a minute). It fits a least-squares line with guards: at least 10 points over 20 min, a fall of at least
10 MB/h, R² of at least 0.9, a maximum of 720 h, a staleness limit, and a reset when the clock goes back
(forecast.py).
- The trend is seeded from `disk_samples` after a restart, both in the daemon and in the Live tab.
- Read-only volumes are skipped, except the boot volume (`opts` is a list, so `"ro" not in opts` is
  correct).
- The message matches the task exactly ("At this rate, Macintosh HD is full in about 3 h") and appears
  in the alert, the menu bar disk line, the Live tab (as a `$eta` template variable, D-055) and History.
- The tests are thorough: the fit, noise, sudden drop, slow fall, window, clock jump, staleness, seeding,
  wording, engine, limits, read-only volumes and a markup-looking label.
- Weak point: the rule's logic leaks into `Engine.evaluate`, with a special case that holds the forecast
  back after a `disk_free` alert (alerts.py:170-182). It uses the forecast's own cooldown, not
  `disk_free`'s.

**Y** computes a Theil-Sen fit over 10-minute medians of the last 24 h from the database. It runs every
300 s on the monitor thread, the result is cached, and it is attached to each snapshot as `forecasts`.
- The design is robust: the trend restarts after a cleanup jump, the slope uses timestamps so a sleep
  gap doesn't bend it, and an unreadable database means no forecast rather than a crash.
- The daemon-level tests are good: the refresh cadence, ejected volumes, the rule switched off, and a
  broken database.
- But the forecast is only an alert. The menu, the Live tab and History never show "full in about N h".
- It needs 2 h of history before anything appears.
- It works out the volume's size back from `pct_used`.
- One test assertion has leftover `+ 0` terms (test_daemon.py:458).
- The decision is numbered D-060, leaving a gap after D-057.

**Verdict: X better.** X shows the forecast wherever disk space is shown, which is what the task's
example wording asks for. Y only alerts. X's in-memory trend never queries the database on the sampling
path. X's tests are broader: format, trend window, clock jump, seeding, read-only volumes and markup.
Y's statistics are more robust to APFS noise, but the visible feature is thinner.

Bugs:
- X, low: the hold-back after a `disk_free` alert uses the forecast's cooldown.
- Y, low/feature gap: no forecast in the menu or dashboard.
- Both, cosmetic: the spike "peak" keeps the largest hours-left, where lower is worse. Base does the
  same for `disk_free`.

---

## Task 55: `spike-log doctor`

| | C | T | R | Q |
|---|---|---|---|---|
| X | 8 | 7 | 8 | 8 |
| Y | 8 | 8 | 7 | 7 |

**X** has dependency-injected checks (plist, launcher, runner, stat function, clock) with `ok`, `info`,
`warn` and `fail` levels. Every subprocess has a 5 s timeout. `/bin/ps` is checked with `stat` only. The
database is opened with `mode=ro` only if it exists, and a damaged one is left in place. There is a
`Fix:` line per problem, exit 1 only on fail, and docs in README, usage, ARCHITECTURE and D-058.
- **Test bug:** `test_cli_doctor_runs_without_the_real_mac` patches `doctor.run_command`, but the checks
  took `run_command` as a default argument when they were defined. The test therefore runs the real
  `xcode-select -p` (confirmed with `inspect.signature`). It is harmless and read-only, but the test
  doesn't do what its name says.
- No per-check exception guard: an unexpected `OSError` (for example from `path.stat()`) gives a
  traceback.
- An older but still working Cellar path in the login item is a FAIL.

**Y** runs a list of checks, each inside `try/except`, so a crashing check shows as FAIL and the others
still run. It adds a stale-sample warning that applies only while the Stat Collector runs, and treats an
old Cellar path as a warning, which is more accurate after `brew upgrade`.
- An autouse fixture makes any real subprocess fail the test, which is good P6 hygiene.
- It reuses `control._launchctl`, which has no timeout, and private `control._target`. It imports
  `cli.DAMAGED_HINT` from inside doctor, which reverses the dependency.
- One test assertion is a tautology: `(... and ...) or r.level == "ok"`.
- The decision is numbered D-061, a gap.

**Verdict: tie.** X is better structured: injectable inputs and timeouts on every subprocess
(doctor.py:33-34), and clearer `Fix:` output. Y is more robust at run time: the per-check guard in
`run_checks`, the warning (not FAIL) for an old Cellar path, and the stale-sample check. Its tests are
better isolated. Each has small defects of similar weight.

Bugs:
- X, low: the CLI test runs the real `xcode-select` because of default-argument binding.
- X, low: no crash guard per check.
- X, low: a stale Cellar path is FAIL.
- Y, low: launchctl has no timeout.

---

## Summary

| Task | X (C/T/R/Q) | Y (C/T/R/Q) | Verdict | Main reason |
|---|---|---|---|---|
| 1 Pause | 8/8/8/8 | 7/7/7/7 | **X** | Until tomorrow ends at 06:00, not midnight; pure, time-zone-safe tests |
| 11 Rule switches | 9/9/8/8 | 8/7/6/7 | **X** | Every rule tested in the engine and the UI; usage.md updated |
| 14 Thermal ⏱ | 6/7/6/7 | 9/8/8/8 | **Y** | X shows thermal spikes as "2.0 GB"; Y has real before/after P1 numbers |
| 16 Disk forecast | 8/8/8/7 | 7/7/7/7 | **X** | Forecast shown in the menu, Live tab and alert; broader tests |
| 55 doctor | 8/7/8/8 | 8/8/7/7 | tie | X: better injection and timeouts; Y: crash isolation, better test isolation |

No change breaks a principle outright. Both sides added changelog entries and decision records, put new
numbers in `config.LIMITS` and passed the comment check. The only real functional bug of medium severity
is in 14-X.
