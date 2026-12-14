from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from attendance import day_bounds_utc, decide, late_after, local_date

YGN = ZoneInfo("Asia/Yangon")  # UTC+06:30


def at(hh: int, mm: int, ss: int = 0, day: int = 15) -> datetime:
    return datetime(2026, 12, day, hh, mm, ss, tzinfo=YGN)


def test_late_boundary_is_start_plus_grace():
    assert late_after().strftime("%H:%M") == "09:10"


@pytest.mark.parametrize(
    "moment,status",
    [
        (at(8, 55), "on_time"),
        (at(9, 10, 0), "on_time"),
        (at(9, 10, 1), "late"),
        (at(9, 11), "late"),
        (at(13, 0), "late"),
    ],
)
def test_first_scan_is_check_in(moment, status):
    d = decide(None, moment)
    assert d.action == "check_in"
    assert d.status == status


def test_utc_time_is_judged_in_yangon():
    # 02:40 UTC = 09:10 in Yangon (on time); 02:41 UTC = 09:11 (late)
    assert decide(None, datetime(2026, 12, 15, 2, 40, tzinfo=UTC)).status == "on_time"
    assert decide(None, datetime(2026, 12, 15, 2, 41, tzinfo=UTC)).status == "late"


def test_rescan_within_cooldown_records_nothing():
    first = at(8, 52)
    d = decide(first, first + timedelta(seconds=30))
    assert d.action == "cooldown"
    assert d.last_time == first


def test_later_scan_is_check_out():
    d = decide(at(8, 52), at(17, 31))
    assert d.action == "check_out"
    assert d.status is None


def test_cooldown_ends_after_60_seconds():
    first = at(8, 52)
    assert decide(first, first + timedelta(seconds=60)).action == "check_out"


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        decide(None, datetime(2026, 12, 15, 9, 0))


def test_local_day_boundaries():
    start, end = day_bounds_utc(date(2026, 12, 15))
    assert start == datetime(2026, 12, 14, 17, 30, tzinfo=UTC)  # 00:00 Yangon
    assert end - start == timedelta(days=1)
    # 23:59 UTC on the 14th is already the 15th in Yangon
    assert local_date(datetime(2026, 12, 14, 23, 59, tzinfo=UTC)) == date(2026, 12, 15)
