"""Read-only attendance tools for the AI assistant.

Every number is computed here, in Python, from one snapshot of the last 7 days.
The model only chooses which tool to call and phrases the result. Tools never
return face data, photos, phone numbers or ids.
"""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import db
from attendance import local_date, now_utc, tz

WINDOW_DAYS = 7
HONORIFICS = {"u", "daw", "ko", "ma", "maung", "mg", "saw", "naw", "nang", "sai"}
STATUSES = ("on_time", "late")


@dataclass
class Snapshot:
    today: date
    employees: list[dict]
    rows: list[dict]  # daily_attendance rows in the window
    by_key: dict[tuple[str, str], dict] = field(init=False)

    def __post_init__(self) -> None:
        self.by_key = {(r["employee_id"], r["day"]): r for r in self.rows}

    @property
    def start(self) -> date:
        return self.today - timedelta(days=WINDOW_DAYS - 1)


def load_snapshot(now: datetime | None = None) -> Snapshot:
    today = local_date(now or now_utc())
    start = today - timedelta(days=WINDOW_DAYS - 1)
    return Snapshot(today, db.list_employees(), db.daily_rows(start, today))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _clock(iso: str | None) -> str | None:
    if not iso:
        return None
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz()).strftime("%H:%M")


def _parse_day(value: Any, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return default


def _range(snap: Snapshot, start: Any, end: Any) -> tuple[date, date, str | None]:
    """Clamp a requested range to the 7 days we keep; say so if we had to."""
    s = _parse_day(start, snap.start)
    e = _parse_day(end, snap.today)
    if s > e:
        s, e = e, s
    note = None
    if s < snap.start or e > snap.today:
        note = (
            f"Only {snap.start.isoformat()} to {snap.today.isoformat()} is kept "
            "(the last 7 days); days outside that have no data."
        )
    s, e = max(s, snap.start), min(e, snap.today)
    return s, e, note


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _is_workday(d: date) -> bool:
    return d.weekday() < 5


def _registered_on(emp: dict) -> date | None:
    """Real users count from the day they registered; the sample company always existed."""
    if emp.get("is_sample") or not emp.get("created_at"):
        return None
    return local_date(datetime.fromisoformat(emp["created_at"].replace("Z", "+00:00")))


def _expected(emp: dict, d: date) -> bool:
    """Should this person have checked in on day d (a work day after they registered)?"""
    reg = _registered_on(emp)
    return _is_workday(d) and (reg is None or d >= reg)


def _status(snap: Snapshot, emp: dict, d: date) -> str:
    row = snap.by_key.get((emp["id"], d.isoformat()))
    if row:
        return row["status"]
    if not _is_workday(d):
        return "weekend"
    if not _expected(emp, d):
        return "not_registered_yet"
    return "not_arrived" if d == snap.today else "absent"


def _person(emp: dict) -> dict:
    p = {"name": emp["full_name"], "department": emp["department"]}
    if emp.get("position"):
        p["position"] = emp["position"]
    if emp.get("is_sample"):
        p["sample"] = True
    return p


def _norm(name: str) -> str:
    words = re.sub(r"[^a-z ]", " ", name.lower()).split()
    return " ".join(w for w in words if w not in HONORIFICS)


def _matches(snap: Snapshot, name: str) -> list[dict]:
    """Best name matches: exact, then contains, then fuzzy. Ignores Ko/Ma/U/Daw."""
    q_full = " ".join(re.sub(r"[^a-z ]", " ", name.lower()).split())
    q = _norm(name) or q_full
    if not q:
        return []
    exact = [e for e in snap.employees if " ".join(e["full_name"].lower().split()) == q_full]
    if exact:
        return exact
    core = [e for e in snap.employees if _norm(e["full_name"]) == q]
    if core:
        return core
    contains = [e for e in snap.employees if q in _norm(e["full_name"])]
    if contains:
        return contains
    scored = [
        (difflib.SequenceMatcher(None, q, _norm(e["full_name"])).ratio(), e) for e in snap.employees
    ]
    scored.sort(key=lambda t: t[0], reverse=True)
    return [e for score, e in scored if score >= 0.6][:3]


def _one_person(snap: Snapshot, name: Any) -> tuple[dict | None, dict | None]:
    """(employee, None) or (None, error result for the model)."""
    found = _matches(snap, str(name or ""))
    if not found:
        return None, {"error": "no_match", "message": f"Nobody called '{name}' is registered."}
    if len(found) > 1:
        return None, {
            "error": "ambiguous",
            "message": "More than one person matches. Ask which one.",
            "candidates": [_person(e) for e in found],
        }
    return found[0], None


def _department(snap: Snapshot, value: Any) -> str | None:
    if not value:
        return None
    names = sorted({e["department"] for e in snap.employees})
    for n in names:
        if n.lower() == str(value).strip().lower():
            return n
    close = difflib.get_close_matches(str(value).strip().title(), names, n=1, cutoff=0.6)
    return close[0] if close else str(value)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


def get_day_summary(snap: Snapshot, date: Any = None) -> dict:
    d = _parse_day(date, snap.today)
    if not (snap.start <= d <= snap.today):
        return {"date": d.isoformat(), "note": _range(snap, d, d)[2]}
    counts = Counter(_status(snap, e, d) for e in snap.employees)
    expected = sum(1 for e in snap.employees if _expected(e, d))
    result = {
        "date": d.isoformat(),
        "weekday": d.strftime("%A"),
        "registered": len(snap.employees),
        "present": counts["on_time"] + counts["late"],
        "on_time": counts["on_time"],
        "late": counts["late"],
    }
    if d == snap.today:
        result["not_arrived_yet"] = counts["not_arrived"]
    elif _is_workday(d):
        result["absent"] = counts["absent"]
    else:
        result["note"] = "Weekend: nobody is expected to work."
    result["expected_to_work"] = expected
    return result


def list_people(
    snap: Snapshot, status: Any = "present", date: Any = None, department: Any = None
) -> dict:
    d = _parse_day(date, snap.today)
    if not (snap.start <= d <= snap.today):
        return {"date": d.isoformat(), "people": [], "note": _range(snap, d, d)[2]}
    status = str(status or "present").lower()
    dept = _department(snap, department)
    wanted = {
        "present": {"on_time", "late"},
        "on_time": {"on_time"},
        "late": {"late"},
        "not_arrived": {"not_arrived", "absent"},
        "absent": {"not_arrived", "absent"},
        "all": {"on_time", "late", "not_arrived", "absent", "weekend", "not_registered_yet"},
    }.get(status, {"on_time", "late"})
    people = []
    for e in snap.employees:
        if dept and e["department"] != dept:
            continue
        st = _status(snap, e, d)
        if st not in wanted:
            continue
        row = snap.by_key.get((e["id"], d.isoformat()), {})
        people.append({**_person(e), "status": st, "check_in": _clock(row.get("check_in"))})
    people.sort(key=lambda p: (p["check_in"] or "99:99", p["name"]))
    return {
        "date": d.isoformat(),
        "weekday": d.strftime("%A"),
        "status": status,
        "department": dept,
        "count": len(people),
        "people": people,
    }


def find_employee(snap: Snapshot, name: Any) -> dict:
    found = _matches(snap, str(name or ""))
    return {"query": name, "matches": [_person(e) for e in found]}


def get_person_attendance(snap: Snapshot, name: Any, start: Any = None, end: Any = None) -> dict:
    emp, err = _one_person(snap, name)
    if err:
        return err
    s, e, note = _range(snap, start, end)
    days = []
    totals = Counter()
    for d in _days(s, e):
        st = _status(snap, emp, d)
        row = snap.by_key.get((emp["id"], d.isoformat()), {})
        days.append(
            {
                "date": d.isoformat(),
                "weekday": d.strftime("%a"),
                "status": st,
                "check_in": _clock(row.get("check_in")),
            }
        )
        totals[st] += 1
    result = {
        "person": _person(emp),
        "from": s.isoformat(),
        "to": e.isoformat(),
        "on_time_days": totals["on_time"],
        "late_days": totals["late"],
        "absent_days": totals["absent"],
        "work_days": sum(1 for d in _days(s, e) if _expected(emp, d)),
        "days": days,
    }
    if note:
        result["note"] = note
    return result


def get_department_stats(
    snap: Snapshot, department: Any = None, start: Any = None, end: Any = None
) -> dict:
    s, e, note = _range(snap, start, end)
    dept = _department(snap, department)
    stats: dict[str, Counter] = defaultdict(Counter)
    for emp in snap.employees:
        if dept and emp["department"] != dept:
            continue
        c = stats[emp["department"]]
        c["people"] += 1
        for d in _days(s, e):
            st = _status(snap, emp, d)
            if _expected(emp, d) or st in STATUSES:
                c["expected_check_ins"] += 1
            if st in STATUSES:
                c["check_ins"] += 1
                c[st] += 1
            elif st == "absent":
                c["absent"] += 1
    departments = []
    for name, c in sorted(stats.items()):
        exp = c["expected_check_ins"]
        departments.append(
            {
                "department": name,
                "people": c["people"],
                "check_ins": c["check_ins"],
                "on_time": c["on_time"],
                "late": c["late"],
                "absent": c["absent"],
                "attendance_rate_percent": round(100 * c["check_ins"] / exp) if exp else None,
                "late_rate_percent": round(100 * c["late"] / c["check_ins"])
                if c["check_ins"]
                else None,
            }
        )
    result = {"from": s.isoformat(), "to": e.isoformat(), "departments": departments}
    if dept and not departments:
        result["note"] = f"No department called '{department}'."
    if note:
        result["note"] = note
    return result


def get_late_ranking(snap: Snapshot, start: Any = None, end: Any = None, limit: Any = 5) -> dict:
    s, e, note = _range(snap, start, end)
    try:
        n = max(1, min(int(limit or 5), 20))
    except (TypeError, ValueError):
        n = 5
    counts = []
    for emp in snap.employees:
        late = sum(1 for d in _days(s, e) if _status(snap, emp, d) == "late")
        if late:
            counts.append({**_person(emp), "late_days": late})
    counts.sort(key=lambda p: (-p["late_days"], p["name"]))
    # keep everyone tied with the last place shown
    if len(counts) > n:
        cutoff = counts[n - 1]["late_days"]
        counts = [p for p in counts if p["late_days"] >= cutoff]
    result = {"from": s.isoformat(), "to": e.isoformat(), "ranking": counts}
    if not counts:
        result["note"] = "Nobody was late in this period."
    if note:
        result["note"] = note
    return result


# ---------------------------------------------------------------------------
# Schemas for the model (OpenAI tool format)
# ---------------------------------------------------------------------------

_DATE = {"type": "string", "description": "YYYY-MM-DD (company time). Omit for today."}
_FROM = {"type": "string", "description": "Start date YYYY-MM-DD. Omit for 7 days ago."}
_TO = {"type": "string", "description": "End date YYYY-MM-DD. Omit for today."}
_NAME = {
    "type": "string",
    "description": "Person's name in English letters, e.g. 'Ko Aung Kyaw' or 'Aung Kyaw'. "
    "Transliterate Burmese-script names first.",
}


def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required or []},
        },
    }


SCHEMAS = [
    _fn(
        "get_day_summary",
        "Counts for one day: registered, present, on time, late, not arrived / absent.",
        {"date": _DATE},
    ),
    _fn(
        "list_people",
        "Names and check-in times of people with a status on one day.",
        {
            "status": {
                "type": "string",
                "enum": ["present", "on_time", "late", "not_arrived", "all"],
            },
            "date": _DATE,
            "department": {"type": "string"},
        },
        ["status"],
    ),
    _fn(
        "find_employee",
        "Look up people by (part of) a name. Handles misspellings and Ko/Ma/U/Daw.",
        {"name": _NAME},
        ["name"],
    ),
    _fn(
        "get_person_attendance",
        "One person's day-by-day check-ins and totals (on time, late, absent) for a date range.",
        {"name": _NAME, "from": _FROM, "to": _TO},
        ["name"],
    ),
    _fn(
        "get_department_stats",
        "Per department: check-ins, late, absent, attendance rate and late rate for a date range.",
        {
            "department": {"type": "string", "description": "Omit for all departments."},
            "from": _FROM,
            "to": _TO,
        },
    ),
    _fn(
        "get_late_ranking",
        "People ranked by how many days they were late in a date range (ties included).",
        {"from": _FROM, "to": _TO, "limit": {"type": "integer", "minimum": 1, "maximum": 20}},
    ),
]


def run_tool(snap: Snapshot, name: str, args: dict) -> dict:
    """Run a tool by name with model-supplied arguments. Unknown tools/args never raise."""
    args = dict(args or {})
    # schema says from/to; Python functions say start/end
    if "from" in args:
        args["start"] = args.pop("from")
    if "to" in args:
        args["end"] = args.pop("to")
    fn = {
        "get_day_summary": get_day_summary,
        "list_people": list_people,
        "find_employee": find_employee,
        "get_person_attendance": get_person_attendance,
        "get_department_stats": get_department_stats,
        "get_late_ranking": get_late_ranking,
    }.get(name)
    if fn is None:
        return {"error": "unknown_tool", "message": f"There is no tool called {name}."}
    allowed = fn.__code__.co_varnames[1 : fn.__code__.co_argcount]
    return fn(snap, **{k: v for k, v in args.items() if k in allowed})
