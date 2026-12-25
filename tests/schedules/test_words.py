"""Schedules in plain words, and the simple choice a cron expression equals."""

from __future__ import annotations

from typing import Any

import pytest

from agentline.schedule_words import choice, describe, notes
from agentline.schedules import Cron, Schedule


@pytest.mark.parametrize(
    ("cron", "words"),
    [
        ("0 8 * * *", "Every day at 8:00 AM"),
        ("0 8 * * 1-5", "Every weekday at 8:00 AM"),
        ("0 8 * * mon-fri", "Every weekday at 8:00 AM"),
        ("30 17 * * 1,4", "Every Monday and Thursday at 5:30 PM"),
        ("0 9 * * 0,6", "Every Saturday and Sunday at 9:00 AM"),
        ("0 9 * * 7", "Every Sunday at 9:00 AM"),
        ("0 0 1 * *", "Every month on the 1st at 12:00 AM"),
        ("0 12 1,15 * *", "Every month on the 1st and 15th at 12:00 PM"),
        ("0 8,12,17 * * *", "Every day at 8:00 AM, 12:00 PM and 5:00 PM"),
        ("0 * * * *", "Every hour, on the hour"),
        ("1 * * * *", "Every hour, at 1 minute past the hour"),
        ("30 */2 * * *", "Every 2 hours, starting at 12:30 AM"),
        ("30 2-23/6 * * *", "Every day at 2:30 AM, 8:30 AM, 2:30 PM and 8:30 PM"),
        ("*/15 * * * 1-5", "Every 15 minutes, on weekdays"),
        ("* * * * *", "Every minute"),
        ("0 9-17 * * 1-5", "Every hour from 9:00 AM to 5:00 PM, on weekdays"),
        ("0 8 1 1 *", "On the 1st of January at 8:00 AM"),
        ("0 8 * jan,jul mon", "Every Monday at 8:00 AM, in January and July"),
        ("0 8 1 * mon", "On the 1st of the month and every Monday at 8:00 AM"),
        ("@daily", "Every day at 12:00 AM"),
    ],
)
def test_describe(cron: str, words: str) -> None:
    s = Schedule.parse(cron, "America/Chicago")
    assert describe(s) == f"{words}, Chicago time"


@pytest.mark.parametrize("cron", ["5,17 3 * * *", "0 8 */2 * *", "0 8 */2 * mon", "7-9 * * * *"])
def test_no_short_sentence(cron: str) -> None:
    assert describe(Schedule.parse(cron)) is None
    assert choice(Cron.parse(cron)) is None


def test_24_hours_and_zones() -> None:
    assert describe(Schedule.parse("5 17 * * *"), hour12=False) == "Every day at 17:05, UTC"
    s = Schedule.parse("0 0 * * *", "America/Argentina/Buenos_Aires")
    assert describe(s, hour12=False) == "Every day at 00:00, Buenos Aires time"


def test_notes_say_which_months_are_skipped() -> None:
    assert notes(Schedule.parse("0 8 31 * *")) == ["Months that have no 31st are skipped."]
    assert notes(Schedule.parse("0 8 28 * *")) == []
    assert notes(Schedule.parse("0 8 * * *")) == []


@pytest.mark.parametrize(
    ("cron", "want"),
    [
        ("0 8 * * *", {"kind": "daily", "time": "08:00"}),
        ("0 8 * * mon-fri", {"kind": "weekdays", "time": "08:00"}),
        ("5 17 * * 4,1", {"kind": "weekly", "days": [1, 4], "time": "17:05"}),
        ("0 8 31 * *", {"kind": "monthly", "day": 31, "time": "08:00"}),
        ("30 2-23/6 * * *", {"kind": "hours", "every": 6, "time": "02:30"}),
        ("0 * * * *", {"kind": "hours", "every": 1, "time": "00:00"}),
        ("0 8,20 * * *", {"kind": "hours", "every": 12, "time": "08:00"}),
        ("0 8,12 * * *", None),
        ("0 8 1 1 *", None),
        ("0 8 1,15 * *", None),
        ("0 */2 * * 1-5", None),
        ("*/15 * * * *", None),
    ],
)
def test_choice(cron: str, want: dict[str, Any] | None) -> None:
    assert choice(Cron.parse(cron)) == want
