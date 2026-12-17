"""'Golden Lotus Trading' sample employees with a rolling 7-day attendance history.

Sample people have no face (they can never be matched by a scan) and are tagged
is_sample. Each person's day is planned deterministically from (name, date), so
the plan is the same every time it is computed. sync_sample_attendance() inserts
only the events whose time has already passed, so during the day sample people
"arrive" and "leave" like real staff. Run it from the daily cleanup job and before
dashboards are built; it is cheap and safe to run often.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import db
from attendance import check_in_status, day_bounds_utc, local_date, now_utc, tz

WINDOW_DAYS = 7


@dataclass(frozen=True)
class SamplePerson:
    full_name: str
    department: str
    position: str
    late_chance: float  # chance of a late check-in on a work day
    absent_chance: float = 0.04


SAMPLE_PEOPLE: list[SamplePerson] = [
    SamplePerson("Ko Aung Kyaw", "Engineering", "Software Engineer", 0.05),
    SamplePerson("Ma Thandar Win", "Engineering", "QA Engineer", 0.05),
    SamplePerson("Ko Zaw Min Htet", "Engineering", "DevOps Engineer", 0.55),
    SamplePerson("Ma Su Myat Noe", "Sales", "Sales Executive", 0.25),
    SamplePerson("Ko Htet Naing", "Sales", "Sales Manager", 0.05),
    SamplePerson("Ma Ei Phyu Sin", "Marketing", "Content Lead", 0.25),
    SamplePerson("Ko Min Thu", "Marketing", "Graphic Designer", 0.55),
    SamplePerson("Daw Khin Mar Lwin", "HR", "HR Manager", 0.05),
    SamplePerson("Ma Hnin Wai Phyo", "Finance", "Accountant", 0.05),
    SamplePerson("U Tun Tun Oo", "Finance", "Finance Manager", 0.05),
    SamplePerson("Ko Kyaw Zin Latt", "Operations", "Logistics Officer", 0.25),
    SamplePerson("Ma May Thu Kyaw", "Operations", "Office Admin", 0.05),
]


@dataclass(frozen=True)
class PlannedDay:
    check_in: datetime | None


def _at(day: date, seconds_after_midnight: int) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz()) + timedelta(seconds=seconds_after_midnight)


def plan_day(person: SamplePerson, day: date) -> PlannedDay:
    """The person's check-in on a local date (Mon–Fri only). Deterministic."""
    if day.weekday() >= 5:
        return PlannedDay(None)
    rng = random.Random(f"{person.full_name}|{day.isoformat()}")
    if rng.random() < person.absent_chance:
        return PlannedDay(None)
    if rng.random() < person.late_chance:
        arrive = rng.randint(9 * 3600 + 11 * 60, 9 * 3600 + 55 * 60)  # 09:11–09:55
    else:
        arrive = rng.randint(8 * 3600 + 25 * 60, 9 * 3600 + 8 * 60)  # 08:25–09:08
    return PlannedDay(_at(day, arrive))


def ensure_sample_employees() -> dict[str, str]:
    """Create missing sample employees. Returns {full_name: id}."""
    client = db.get_client()
    existing = (
        client.table("employees").select("id, full_name").eq("is_sample", True).execute().data
    )
    ids = {r["full_name"]: r["id"] for r in existing}
    missing = [
        {
            "full_name": p.full_name,
            "department": p.department,
            "position": p.position,
            "is_sample": True,
        }
        for p in SAMPLE_PEOPLE
        if p.full_name not in ids
    ]
    if missing:
        for row in client.table("employees").insert(missing).execute().data:
            ids[row["full_name"]] = row["id"]
    return ids


def sync_sample_attendance(now: datetime | None = None) -> dict[str, int]:
    """Bring sample attendance up to `now` for the last 7 days; drop older sample rows."""
    moment = now or now_utc()
    today = local_date(moment)
    first_day = today - timedelta(days=WINDOW_DAYS - 1)
    window_start, _ = day_bounds_utc(first_day)
    _, window_end = day_bounds_utc(today)

    ids = ensure_sample_employees()
    client = db.get_client()
    sample_ids = list(ids.values())

    # Remove sample history older than the window
    old = (
        client.table("attendance")
        .delete()
        .in_("employee_id", sample_ids)
        .lt("created_at", window_start.isoformat())
        .execute()
        .data
    )

    existing = (
        client.table("attendance")
        .select("employee_id, created_at")
        .eq("event_type", "check_in")
        .in_("employee_id", sample_ids)
        .gte("created_at", window_start.isoformat())
        .lt("created_at", window_end.isoformat())
        .execute()
        .data
    )
    have = {
        (r["employee_id"], local_date(datetime.fromisoformat(r["created_at"]))) for r in existing
    }

    rows = []
    for person in SAMPLE_PEOPLE:
        emp_id = ids[person.full_name]
        for offset in range(WINDOW_DAYS):
            day = first_day + timedelta(days=offset)
            plan = plan_day(person, day)
            at = plan.check_in
            if at is None or at > moment or (emp_id, day) in have:
                continue
            rows.append(
                {
                    "employee_id": emp_id,
                    "event_type": "check_in",
                    "status": check_in_status(at),
                    "created_at": at.isoformat(),
                }
            )
    if rows:
        client.table("attendance").insert(rows).execute()
    return {"inserted": len(rows), "deleted_old": len(old), "sample_people": len(ids)}
