"""Attendance rules (pure functions, no database).

Only check-ins are recorded:

    no check-in yet today   -> check_in  (on_time until WORK_START + GRACE, else late)
    already checked in      -> already   (nothing is recorded; show the earlier time)

"Today" is the calendar day in the company time zone (Asia/Bangkok by default).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from config import settings

Action = Literal["check_in", "already"]
Status = Literal["on_time", "late"]


@dataclass(frozen=True)
class Decision:
    action: Action
    status: Status | None  # only for a new check_in
    last_time: datetime | None  # today's earlier check-in, for "Already checked in at …"


def tz() -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def now_utc() -> datetime:
    return datetime.now(UTC)


def local_date(moment: datetime) -> date:
    return moment.astimezone(tz()).date()


def day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of a local calendar day, in UTC."""
    start = datetime.combine(day, time.min, tzinfo=tz())
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def late_after() -> time:
    """Local clock time after which a check-in is late (WORK_START + GRACE_MINUTES)."""
    hours, minutes = (int(p) for p in settings.work_start.split(":"))
    start = datetime.combine(date(2000, 1, 1), time(hours, minutes))
    return (start + timedelta(minutes=settings.grace_minutes)).time()


def check_in_status(moment: datetime) -> Status:
    local = moment.astimezone(tz()).time()
    return "late" if local > late_after() else "on_time"


def decide(check_in_today: datetime | None, now: datetime) -> Decision:
    """What a successful face scan at `now` should record.

    `check_in_today` is this person's check-in time on the same local day, or None.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if check_in_today is None:
        return Decision("check_in", check_in_status(now), None)
    return Decision("already", None, check_in_today)
