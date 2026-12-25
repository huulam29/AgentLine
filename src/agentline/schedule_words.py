"""A schedule in plain words, and the simple choice it equals (phase 82).

`describe(schedule)` -> "Every weekday at 8:00 AM, Chicago time". A cron expression that has no
short sentence gives None; the UI then says "Custom timing" and shows the next dates.

`choice(cron)` -> what the "Run on a schedule" form shows, or None when the form can't express it
(it stays under Advanced, as written):

    {"kind": "daily" | "weekdays", "time": "08:00"}
    {"kind": "weekly", "days": [1, 4], "time": "08:00"}      0 = Sunday
    {"kind": "monthly", "day": 15, "time": "08:00"}
    {"kind": "hours", "every": 6, "time": "02:30"}           time: the first run of the day

This is the only place that puts a cron expression into words; the web asks for the sentence and
only turns a choice into cron (`web/src/lib/schedules.ts`).
"""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from agentline.schedules import Cron, Schedule

DAY_NAMES = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
)  # fmt: skip
WEEK = (1, 2, 3, 4, 5, 6, 0)  # the order days are read out in
WEEKDAYS = frozenset({1, 2, 3, 4, 5})
WEEKEND = frozenset({0, 6})
MAX_LISTED = 6


def clock_time(hour: int, minute: int, hour12: bool = True) -> str:
    if not hour12:
        return f"{hour:02d}:{minute:02d}"
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def ordinal(n: int) -> str:
    if n % 100 in (11, 12, 13):
        return f"{n}th"
    return f"{n}" + {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def zone_name(schedule: Schedule) -> str:
    """`America/Chicago` -> `Chicago time`; UTC stays UTC."""
    key = getattr(schedule.tz, "key", "UTC")
    if key.split("/")[-1] in ("UTC", "GMT", "UCT", "Universal", "Zulu") or "/" not in key:
        return key
    return f"{key.split('/')[-1].replace('_', ' ')} time"


def _step(values: frozenset[int], size: int) -> int | None:
    """N when the values are every N, evenly around the clock (0-23 or 0-59)."""
    v = sorted(values)
    if len(v) < 2 or size % len(v):
        return None
    n = size // len(v)
    return n if v[0] < n and all(b - a == n for a, b in pairwise(v)) else None


def _when(c: Cron, hour12: bool) -> tuple[str, bool] | None:
    """The time of day, and whether it is a fixed time ("at 8:00 AM") or a rhythm ("every 2
    hours")."""
    hours, minutes = sorted(c.hours), sorted(c.minutes)
    if len(minutes) == 1:
        m = minutes[0]
        n = _step(c.hours, 24)
        if n is not None and n <= 4:
            if n == 1:
                past = "on the hour" if m == 0 else f"at {m} minute{'s' * (m != 1)} past the hour"
                return f"every hour, {past}", False
            return f"every {n} hours, starting at {clock_time(hours[0], m, hour12)}", False
        if len(hours) <= MAX_LISTED:
            return f"at {_list([clock_time(h, m, hour12) for h in hours])}", True
        if m == 0 and hours == list(range(hours[0], hours[-1] + 1)):
            first, last = (clock_time(h, 0, hour12) for h in (hours[0], hours[-1]))
            return f"every hour from {first} to {last}", False
        return None
    if len(hours) == 24:
        if len(minutes) == 60:
            return "every minute", False
        n = _step(c.minutes, 60)
        if n is not None and minutes[0] == 0:
            return f"every {n} minutes", False
    return None


def _days(c: Cron) -> tuple[str, str] | None:
    """The days, for a fixed time ("every weekday") and after a rhythm ("on weekdays")."""
    all_dom, all_dow = len(c.days) == 31, len(c.weekdays) == 7
    if all_dom and all_dow:
        return "every day", ""
    named = [d for d in WEEK if d in c.weekdays]
    if all_dom:
        if c.weekdays == WEEKDAYS:
            return "every weekday", "on weekdays"
        if c.weekdays == WEEKEND:
            return "every Saturday and Sunday", "on Saturdays and Sundays"
        return (
            f"every {_list([DAY_NAMES[d] for d in named])}",
            f"on {_list([DAY_NAMES[d] + 's' for d in named])}",
        )
    if len(c.days) > MAX_LISTED:
        return None
    dom = f"on the {_list([ordinal(d) for d in sorted(c.days)])}"
    if all_dow:
        return f"every month {dom}", f"{dom} of the month"
    if c.dom_any or c.dow_any:  # both must match: too rare to have a clear short sentence
        return None
    either = f"{dom} of the month and every {_list([DAY_NAMES[d] for d in named])}"
    return either, either


def describe(schedule: Schedule, hour12: bool = True) -> str | None:
    c = schedule.cron
    when, days = _when(c, hour12), _days(c)
    if when is None or days is None:
        return None
    text, fixed = when
    if fixed:
        text = f"{days[0]} {text}"
    elif days[1]:
        text = f"{text}, {days[1]}"
    if len(c.months) != 12:
        months = _list([MONTH_NAMES[m - 1] for m in sorted(c.months)])
        if fixed and text.startswith("every month "):
            text = text.removeprefix("every month ").replace(" at ", f" of {months} at ", 1)
        else:
            text = f"{text}, in {months}"
    return f"{text[0].upper()}{text[1:]}, {zone_name(schedule)}"


def notes(schedule: Schedule) -> list[str]:
    """What might surprise someone about this schedule."""
    c = schedule.cron
    late = [d for d in sorted(c.days) if d > 28]
    if late and len(c.days) <= MAX_LISTED and len(c.months) > 1:
        return [f"Months that have no {_list([ordinal(d) for d in late])} are skipped."]
    return []


def choice(c: Cron) -> dict[str, Any] | None:
    if len(c.months) != 12 or len(c.minutes) != 1:
        return None
    minute, hours = min(c.minutes), sorted(c.hours)
    time = f"{hours[0]:02d}:{minute:02d}"
    all_dom, all_dow = len(c.days) == 31, len(c.weekdays) == 7
    if len(hours) > 1:
        n = _step(c.hours, 24)
        return {"kind": "hours", "every": n, "time": time} if n and all_dom and all_dow else None
    if all_dom and all_dow:
        return {"kind": "daily", "time": time}
    if all_dom:
        if c.weekdays == WEEKDAYS:
            return {"kind": "weekdays", "time": time}
        return {"kind": "weekly", "days": sorted(c.weekdays), "time": time}
    if all_dow and len(c.days) == 1:
        return {"kind": "monthly", "day": min(c.days), "time": time}
    return None
