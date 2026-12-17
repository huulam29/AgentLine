"""Reading when a provider's usage limit resets (agentline.runners.common.usage_limit_resume)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from agentline.runners.common import USAGE_LIMIT_WAIT_S, usage_limit_resume

CHICAGO = ZoneInfo("America/Chicago")
NOW = datetime(2026, 12, 16, 20, 58, tzinfo=CHICAGO).timestamp()  # 8:58 pm in Chicago


def test_claude_code_session_limit_resets_after_midnight() -> None:
    text = "You've hit your session limit · resets 12:30am (America/Chicago)"
    at = datetime.fromtimestamp(usage_limit_resume(text, NOW) or 0, CHICAGO)
    assert (at.day, at.hour, at.minute) == (17, 0, 30)


def test_reset_later_today_and_pm() -> None:
    at = usage_limit_resume("You've hit your limit · resets 11pm (America/Chicago)", NOW)
    assert datetime.fromtimestamp(at or 0, CHICAGO).strftime("%d %H:%M") == "16 23:00"


def test_epoch_form() -> None:
    later = int(NOW) + 3600
    assert usage_limit_resume(f"Claude AI usage limit reached|{later}", NOW) == later


def test_no_time_waits_a_while() -> None:
    assert usage_limit_resume("Rate limit reached for requests", NOW) == NOW + USAGE_LIMIT_WAIT_S


def test_unknown_zone_uses_local_time() -> None:
    assert usage_limit_resume("hit your weekly limit · resets 9am (Mars/Base)", NOW) is not None


def test_other_errors_are_not_limits() -> None:
    assert usage_limit_resume("ran out of turns", NOW) is None
    assert usage_limit_resume("", NOW) is None
