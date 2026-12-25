"""Paused schedules, what scheduled runs start with, and since when a schedule counts: no time
before it was set, changed or resumed ever runs, also after a restart (spec 014)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from agentline.app import App
from agentline.schedules import ScheduleLoop, ScheduleState, next_fire_times, scheduled
from tests.schedules.test_loop import Clock, fired, make_app, pipeline, utc
from tests.schedules.test_spec import issues, spec


def engine(app: App, clock: Clock, *pipelines: object, reload: bool = False) -> ScheduleLoop:
    """What `run_schedules` does at start (or on a live reload), then one tick."""
    sl = ScheduleLoop(app, scheduled(pipelines), clock)
    ScheduleState().reconcile(sl.pipelines, [], clock.now, gone=reload)
    sl.tick()
    return sl


def ran(app: App) -> list[str]:
    return [t[:10] for t in fired(app)]


def test_input_is_merged_and_the_engine_fields_win(tmp_path: Path) -> None:
    p = pipeline(input='{ text: "Summarize the news", topics: [a, b] }')
    app = make_app(tmp_path / "db", p)
    engine(app, Clock(utc(2026, 10, 19, 2, 0, 5)), p)
    with app.ledger.tx() as tx:
        [run] = tx.list_runs(None, 5)
    assert run.payload == {
        "text": "Summarize the news",
        "topics": ["a", "b"],
        "scheduled_for": "2026-10-19T02:00:00Z",
        "pipeline": "nightly",
    }


def test_paused_never_fires_and_resuming_skips_the_paused_time(tmp_path: Path) -> None:
    on, paused = pipeline(), pipeline(enabled="false")
    app = make_app(tmp_path / "db", on)
    clock = Clock(utc(2026, 10, 12, 2, 0, 5))
    engine(app, clock, on)
    clock.now = utc(2026, 10, 12, 10)
    engine(app, clock, paused, reload=True)
    clock.now = utc(2026, 10, 15, 2, 0, 5)
    engine(app, clock, paused, reload=True)
    assert ran(app) == ["2026-10-12"]
    clock.now = utc(2026, 10, 19, 10)  # resumed after 02:00
    engine(app, clock, on, reload=True)
    clock.now = utc(2026, 10, 19, 11)  # and the engine restarted
    engine(app, clock, on)
    assert ran(app) == ["2026-10-12"]
    clock.now = utc(2026, 10, 20, 12)  # a time really missed after resuming is caught up
    engine(app, clock, on)
    assert ran(app) == ["2026-10-12", "2026-10-20"]


def test_paused_and_resumed_in_the_file_while_the_engine_was_off(tmp_path: Path) -> None:
    on, paused = pipeline(catchup="all"), pipeline(enabled="false")
    app = make_app(tmp_path / "db", on)
    clock = Clock(utc(2026, 10, 12, 2, 0, 5))
    engine(app, clock, on)
    clock.now = utc(2026, 10, 13, 1)
    engine(app, clock, paused)
    clock.now = utc(2026, 10, 19, 10)
    engine(app, clock, on)
    assert ran(app) == ["2026-10-12"]


def test_a_resume_between_two_ticks_drops_what_came_before(tmp_path: Path) -> None:
    """Paused and resumed through the API faster than the loop looks: the loop's own place is
    older than the resume."""
    p = pipeline()
    app = make_app(tmp_path / "db", p)
    clock = Clock(utc(2026, 10, 19, 1, 59, 50))
    sl = engine(app, clock, p)
    state = ScheduleState()
    state.note("nightly", None, utc(2026, 10, 19, 1, 59, 55))
    state.note("nightly", sl.pipelines[0].schedule, utc(2026, 10, 19, 2, 0, 5))
    clock.now = utc(2026, 10, 19, 2, 0, 20)
    state.reconcile(sl.pipelines, [], clock.now, gone=True)
    sl.tick()
    assert fired(app) == []


def test_a_new_time_never_runs_for_earlier_today(tmp_path: Path) -> None:
    nine, eight = pipeline(cron="0 9 * * *"), pipeline(cron="0 8 * * *")
    app = make_app(tmp_path / "db", nine)
    clock = Clock(utc(2026, 10, 19, 9, 0, 5))
    engine(app, clock, nine)
    clock.now = utc(2026, 10, 20, 8, 30)
    engine(app, clock, eight, reload=True)
    clock.now = utc(2026, 10, 20, 8, 40)
    engine(app, clock, eight)
    assert ran(app) == ["2026-10-19"]


def test_a_time_missed_after_setting_the_schedule_is_caught_up(tmp_path: Path) -> None:
    """Set in the evening, computer off at 02:00: the first run still happens (before, a
    schedule that had never fired caught up nothing)."""
    p = pipeline()
    app = make_app(tmp_path / "db", p)
    ScheduleState().reconcile([], [], utc(2026, 10, 1))  # an engine that ran before
    clock = Clock(utc(2026, 10, 18, 20))
    ScheduleState().note("nightly", scheduled([p])[0].schedule, clock.now)
    engine(app, clock, p, reload=True)
    clock.now = utc(2026, 10, 19, 10)
    engine(app, clock, p)
    assert fired(app) == ["2026-10-19T02:00:00Z"]


def test_an_upgrade_keeps_catching_up(tmp_path: Path) -> None:
    p = pipeline()
    app = make_app(tmp_path / "db", p)
    clock = Clock(utc(2026, 10, 15, 2, 0, 5))
    ScheduleLoop(app, scheduled([p]), clock).tick()  # the version before: no state file
    clock.now = utc(2026, 10, 19, 12)
    engine(app, clock, p)
    assert ran(app) == ["2026-10-15", "2026-10-19"]


def test_a_pipeline_that_does_not_load_for_a_while_keeps_its_place(tmp_path: Path) -> None:
    p = pipeline()
    app = make_app(tmp_path / "db", p)
    clock = Clock(utc(2026, 10, 15, 2, 0, 5))
    engine(app, clock, p)
    clock.now = utc(2026, 10, 16, 1)
    engine(app, clock)  # started with a broken file
    clock.now = utc(2026, 10, 19, 12)
    engine(app, clock, p)
    assert ran(app) == ["2026-10-15", "2026-10-19"]


def test_a_broken_state_file_is_ignored(tmp_path: Path) -> None:
    s = ScheduleState()
    s.path.parent.mkdir(parents=True, exist_ok=True)
    s.path.write_text("{oops")
    p = pipeline()
    app = make_app(tmp_path / "db", p)
    engine(app, Clock(utc(2026, 10, 19, 2, 0, 5)), p)
    assert fired(app) == ["2026-10-19T02:00:00Z"]


@pytest.mark.parametrize(
    ("day", "want"),
    [  # Chicago: 2026-03-08 has no 02:30; on 2026-11-01 01:30 happens twice
        (("30 2 * * *", utc(2026, 3, 8, 6)), utc(2026, 3, 8, 8, 30)),  # 03:30 local
        (("30 1 * * *", utc(2026, 11, 1, 5)), utc(2026, 11, 1, 6, 30)),  # the first one
    ],
)
def test_dst_days(day: tuple[str, datetime], want: datetime) -> None:
    [sp] = scheduled([pipeline(cron=day[0], timezone="America/Chicago")])
    first = sp.schedule.next_after(day[1])
    assert first == want
    assert (sp.schedule.next_after(first) - first).total_seconds() > 22 * 3600


def test_paused_in_the_cli_rows() -> None:
    [row] = next_fire_times([pipeline(enabled="false")], utc(2026, 10, 19), 2)
    assert row["next"] == [] and row["paused"] is True


HEAD = '  type: schedule\n  schedule: "@daily"\n'


def test_new_fields_parsed() -> None:
    t = spec(HEAD + "  enabled: false\n  input: { day: 2026-01-01, n: 3 }").trigger
    assert t.enabled is False and t.input == {"day": "2026-01-01", "n": 3}
    t = spec(HEAD).trigger
    assert t.enabled is True and t.input is None


@pytest.mark.parametrize(
    ("extra", "msg"),
    [
        ("  enabled: 3", "enabled must be true or false"),
        ("  input: hello", "input must be a mapping"),
        ("  input: { pipeline: x }", "fill in 'pipeline' themselves"),
        ("  input: { password: hunter2 }", "looks like a password or a key"),
        ("  input: { auth: { apiKey: abcdef } }", "trigger.input.auth.apiKey"),
        ("  input: { text: 'use ghp_FAKEfakeFAKEfake1234 to log in' }", "trigger.input.text"),
    ],
)
def test_bad_new_fields(extra: str, msg: str) -> None:
    got = issues(HEAD + extra)
    assert any(msg in x for x in got), got
    assert not any("hunter2" in x or "ghp_" in x for x in got)


@pytest.mark.parametrize("field", ["enabled: false", "input: { a: 1 }"])
def test_only_on_schedule_triggers(field: str) -> None:
    assert any("only applies to schedule" in x for x in issues(f"  type: manual\n  {field}"))


def test_ordinary_input_is_not_a_credential() -> None:
    text = "  input: { ticket_key: OPS-12, text: 'Reset my password, token count 5', token: '' }"
    assert issues(HEAD + text) == []
