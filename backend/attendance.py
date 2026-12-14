"""Attendance rules (pure functions, no database).

    no event yet today                  -> check_in  (on_time until WORK_START + GRACE, else late)
    last event < SCAN_COOLDOWN ago      -> cooldown  (nothing is recorded)
    otherwise                           -> check_out (every later scan updates the check-out time)

"Today" is the calendar day in the company time zone (Asia/Yangon by default).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from config import settings

Action = Literal["check_in", "check_out", "cooldown"]
Status = Literal["on_time", "late"]


@dataclass(frozen=True)
class Decision:
    action: Action
    status: Status | None  # only for check_in
    last_time: datetime | None  # the previous event, for "Already recorded at …"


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


def decide(last_event_today: datetime | None, now: datetime) -> Decision:
    """What a successful face scan at `now` should record.

    `last_event_today` is the time of this person's latest attendance event on the
    same local day (None if they haven't scanned today).
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if last_event_today is None:
        return Decision("check_in", check_in_status(now), None)
    if now - last_event_today < timedelta(seconds=settings.scan_cooldown_seconds):
        return Decision("cooldown", None, last_event_today)
    return Decision("check_out", None, last_event_today)
