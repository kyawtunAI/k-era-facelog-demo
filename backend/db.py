"""Supabase access (server only, service_role key).

Every read and write of employees, attendance, thumbnails and rate limits goes
through this module. Face vectors are sent in pgvector's text format "[a,b,…]".
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any

import numpy as np
from supabase import Client, create_client

from attendance import day_bounds_utc, now_utc
from config import settings

BUCKET = "faces"
SIGNED_URL_SECONDS = 3600

EMPLOYEE_FIELDS = (
    "id, full_name, department, position, phone, is_sample, photo_path, created_at, expires_at"
)


class DbError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


@lru_cache(maxsize=1)
def get_client() -> Client:
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def ping() -> bool:
    """True if the database answers a trivial query."""
    if not settings.supabase_configured:
        return False
    try:
        get_client().table("employees").select("id").limit(1).execute()
        return True
    except Exception:
        return False


def _vector(vec: np.ndarray) -> str:
    return "[" + ",".join(f"{float(v):.7f}" for v in vec) + "]"


def _iso(moment: datetime) -> str:
    return moment.isoformat()


# ---------------------------------------------------------------------------
# Employees
# ---------------------------------------------------------------------------


def count_real_employees() -> int:
    res = (
        get_client()
        .table("employees")
        .select("id", count="exact")
        .eq("is_sample", False)
        .limit(1)
        .execute()
    )
    return res.count or 0


def create_employee(info: dict[str, Any], embedding: np.ndarray, thumbnail_jpeg: bytes) -> dict:
    """Insert a real (non-sample) employee and upload their thumbnail.

    `info` has full_name, department, position, phone. If the upload fails the row
    is removed again, so there is never an employee without a photo.
    """
    if count_real_employees() >= settings.max_employees:
        raise DbError("too_many_employees", f"limit {settings.max_employees}")

    now = now_utc()
    employee_id = str(uuid.uuid4())
    photo_path = f"{employee_id}.jpg"
    row = {
        "id": employee_id,
        "full_name": info["full_name"],
        "department": info["department"],
        "position": info.get("position") or None,
        "phone": info.get("phone") or None,
        "face_embedding": _vector(embedding),
        "photo_path": photo_path,
        "is_sample": False,
        "consent_at": _iso(now),
        "expires_at": _iso(now + timedelta(days=settings.retention_days)),
    }
    client = get_client()
    created = client.table("employees").insert(row).execute().data[0]
    try:
        client.storage.from_(BUCKET).upload(
            photo_path, thumbnail_jpeg, {"content-type": "image/jpeg", "upsert": "true"}
        )
    except Exception:
        client.table("employees").delete().eq("id", employee_id).execute()
        raise
    created.pop("face_embedding", None)
    return created


def get_employee(employee_id: str) -> dict | None:
    rows = (
        get_client()
        .table("employees")
        .select(EMPLOYEE_FIELDS)
        .eq("id", employee_id)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def list_employees() -> list[dict]:
    return get_client().table("employees").select(EMPLOYEE_FIELDS).order("full_name").execute().data


def find_match(embedding: np.ndarray, min_similarity: float | None = None) -> dict | None:
    """Closest real employee if similarity ≥ threshold, else None. Never returns samples."""
    threshold = settings.match_threshold if min_similarity is None else min_similarity
    rows = (
        get_client()
        .rpc("match_face", {"query": _vector(embedding), "min_similarity": threshold})
        .execute()
        .data
    )
    return rows[0] if rows else None


def delete_employee(employee_id: str) -> bool:
    """Delete one employee: thumbnail, row and (by cascade) attendance. False if not found."""
    employee = get_employee(employee_id)
    if employee is None:
        return False
    client = get_client()
    if employee.get("photo_path"):
        client.storage.from_(BUCKET).remove([employee["photo_path"]])
    client.table("employees").delete().eq("id", employee_id).execute()
    return True


def _delete_many(rows: list[dict]) -> int:
    if not rows:
        return 0
    client = get_client()
    paths = [r["photo_path"] for r in rows if r.get("photo_path")]
    for i in range(0, len(paths), 100):
        client.storage.from_(BUCKET).remove(paths[i : i + 100])
    ids = [r["id"] for r in rows]
    for i in range(0, len(ids), 100):
        client.table("employees").delete().in_("id", ids[i : i + 100]).execute()
    return len(ids)


def wipe_real_employees() -> int:
    """Delete every real (non-sample) employee. Sample data stays."""
    rows = (
        get_client()
        .table("employees")
        .select("id, photo_path")
        .eq("is_sample", False)
        .execute()
        .data
    )
    return _delete_many(rows)


def delete_expired(now: datetime | None = None) -> int:
    """Delete real employees past their 7-day expiry."""
    moment = now or now_utc()
    rows = (
        get_client()
        .table("employees")
        .select("id, photo_path")
        .eq("is_sample", False)
        .lt("expires_at", _iso(moment))
        .execute()
        .data
    )
    return _delete_many(rows)


def photo_urls(paths: list[str]) -> dict[str, str]:
    """Short-lived signed URLs for thumbnails, keyed by path (owner view only)."""
    paths = [p for p in paths if p]
    if not paths:
        return {}
    res = get_client().storage.from_(BUCKET).create_signed_urls(paths, SIGNED_URL_SECONDS)
    urls = {}
    for item in res:
        url = item.get("signedURL") or item.get("signedUrl")
        if item.get("path") and url:
            urls[item["path"]] = url
    return urls


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------


def last_event_on(employee_id: str, day: date) -> dict | None:
    start, end = day_bounds_utc(day)
    rows = (
        get_client()
        .table("attendance")
        .select("id, event_type, status, created_at")
        .eq("employee_id", employee_id)
        .gte("created_at", _iso(start))
        .lt("created_at", _iso(end))
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def add_attendance(
    employee_id: str,
    event_type: str,
    status: str | None,
    similarity: float | None,
    at: datetime | None = None,
) -> dict:
    row: dict[str, Any] = {
        "employee_id": employee_id,
        "event_type": event_type,
        "status": status,
        "similarity": similarity,
    }
    if at is not None:
        row["created_at"] = _iso(at)
    return get_client().table("attendance").insert(row).execute().data[0]


def daily_rows(start: date, end: date | None = None) -> list[dict]:
    """Rows of the daily_attendance view for start..end (inclusive, local dates)."""
    query = get_client().table("daily_attendance").select("*").gte("day", start.isoformat())
    query = query.lte("day", (end or start).isoformat())
    return query.order("day").order("check_in").execute().data


def day_overview(day: date) -> list[dict]:
    """Every employee with their attendance on `day` (not_arrived if no check-in).

    Each row: employee_id, full_name, department, position, is_sample, photo_path,
    check_in, check_out, status (on_time / late / not_arrived).
    """
    by_id = {r["employee_id"]: r for r in daily_rows(day)}
    overview = []
    for emp in list_employees():
        row = by_id.get(emp["id"], {})
        overview.append(
            {
                "employee_id": emp["id"],
                "full_name": emp["full_name"],
                "department": emp["department"],
                "position": emp["position"],
                "is_sample": emp["is_sample"],
                "photo_path": emp["photo_path"],
                "check_in": row.get("check_in"),
                "check_out": row.get("check_out"),
                "status": row.get("status") or "not_arrived",
            }
        )
    return overview


def employee_history(employee_id: str, start: date, end: date) -> list[dict]:
    query = get_client().table("daily_attendance").select("*").eq("employee_id", employee_id)
    query = query.gte("day", start.isoformat()).lte("day", end.isoformat())
    return query.order("day").execute().data


# ---------------------------------------------------------------------------
# Rate limits
# ---------------------------------------------------------------------------


def hit_rate_limit(key: str, window_seconds: int, max_hits: int) -> bool:
    """Count one request for `key`. True if still allowed, False if over the limit."""
    args = {"p_key": key, "p_window_seconds": window_seconds, "p_max": max_hits}
    return bool(get_client().rpc("hit_rate_limit", args).execute().data)


def delete_old_rate_limits(older_than: timedelta = timedelta(days=1)) -> None:
    cutoff = now_utc() - older_than
    get_client().table("rate_limits").delete().lt("window_start", _iso(cutoff)).execute()
