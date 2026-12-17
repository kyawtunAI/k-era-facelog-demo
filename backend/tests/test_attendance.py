from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from attendance import day_bounds_utc, decide, late_after, local_date

BKK = ZoneInfo("Asia/Bangkok")  # UTC+07:00


def at(hh: int, mm: int, ss: int = 0, day: int = 15) -> datetime:
    return datetime(2026, 12, day, hh, mm, ss, tzinfo=BKK)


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


def test_utc_time_is_judged_in_bangkok():
    # 02:10 UTC = 09:10 in Bangkok (on time); 02:11 UTC = 09:11 (late)
    assert decide(None, datetime(2026, 12, 15, 2, 10, tzinfo=UTC)).status == "on_time"
    assert decide(None, datetime(2026, 12, 15, 2, 11, tzinfo=UTC)).status == "late"


@pytest.mark.parametrize("later", [timedelta(seconds=20), timedelta(hours=8, minutes=39)])
def test_any_later_scan_the_same_day_records_nothing(later):
    first = at(8, 52)
    d = decide(first, first + later)
    assert d.action == "already"
    assert d.status is None
    assert d.last_time == first


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        decide(None, datetime(2026, 12, 15, 9, 0))


def test_local_day_boundaries():
    start, end = day_bounds_utc(date(2026, 12, 15))
    assert start == datetime(2026, 12, 14, 17, 0, tzinfo=UTC)  # 00:00 Bangkok
    assert end - start == timedelta(days=1)
    # 17:00 UTC on the 14th is already the 15th in Bangkok
    assert local_date(datetime(2026, 12, 14, 17, 0, tzinfo=UTC)) == date(2026, 12, 15)
