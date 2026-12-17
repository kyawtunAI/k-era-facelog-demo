"""Owner view (owner or demo viewer; deletes are owner only) and the daily cleanup job."""

from __future__ import annotations

import hmac
from collections import defaultdict
from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field

import db
import sample_data
from assistant import agent, llm
from attendance import local_date, now_utc
from auth import Viewer, issue_demo_token, require_owner, require_owner_view
from config import settings
from routes_public import summarize, sync_samples_now_and_then
from security import api_error, ip_key, rate_limit

router = APIRouter(prefix="/api")

OwnerView = Annotated[Viewer, Depends(require_owner_view)]
Owner = Annotated[Viewer, Depends(require_owner)]

HISTORY_DAYS = 7
MAX_LOOKBACK_DAYS = 30


def _pick_day(value: date | None) -> date:
    today = local_date(now_utc())
    day = value or today
    if day > today or day < today - timedelta(days=MAX_LOOKBACK_DAYS):
        raise api_error(
            422, "invalid_field", f"Pick a date within the last {MAX_LOOKBACK_DAYS} days."
        )
    return day


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@router.post("/owner/demo-session")
def demo_session(request: Request) -> dict:
    """'Try owner view': a 2-hour read-only session, no account needed."""
    rate_limit("demo_session", ip_key(request), 3600, 10)
    token, expires = issue_demo_token()
    return {"token": token, "role": "demo_viewer", "expires_at": expires.isoformat()}


@router.get("/owner/me")
def owner_me(viewer: OwnerView) -> dict:
    return {"role": viewer.role, "email": viewer.email}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


def last_days_chart(end: date, days: int = HISTORY_DAYS) -> list[dict]:
    """Per day: on time, late, absent (registered, no check-in, work day). Weekends flagged."""
    start = end - timedelta(days=days - 1)
    rows = db.daily_rows(start, end)
    registered = len(db.list_employees())
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"on_time": 0, "late": 0})
    for r in rows:
        if r.get("status") in ("on_time", "late"):
            counts[r["day"]][r["status"]] += 1
    chart = []
    for i in range(days):
        d = start + timedelta(days=i)
        c = counts[d.isoformat()]
        weekend = d.weekday() >= 5
        chart.append(
            {
                "date": d.isoformat(),
                "weekend": weekend,
                "on_time": c["on_time"],
                "late": c["late"],
                # nobody is "absent" on a weekend
                "absent": 0 if weekend else max(registered - c["on_time"] - c["late"], 0),
            }
        )
    return chart


def department_table(rows: list[dict]) -> list[dict]:
    by_dept: dict[str, dict[str, int]] = defaultdict(
        lambda: {"registered": 0, "present": 0, "late": 0}
    )
    for r in rows:
        d = by_dept[r["department"]]
        d["registered"] += 1
        if r["status"] != "not_arrived":
            d["present"] += 1
        if r["status"] == "late":
            d["late"] += 1
    return [{"department": name, **vals} for name, vals in sorted(by_dept.items())]


@router.get("/owner/dashboard")
def owner_dashboard(
    viewer: OwnerView, day: Annotated[date | None, Query(alias="date")] = None
) -> dict:
    sync_samples_now_and_then()
    day = _pick_day(day)
    rows = db.day_overview(day)
    urls = db.photo_urls([r["photo_path"] for r in rows if r.get("photo_path")])
    people = [
        {
            "id": r["employee_id"],
            "full_name": r["full_name"],
            "department": r["department"],
            "position": r["position"],
            "is_sample": r["is_sample"],
            "photo_url": urls.get(r.get("photo_path") or ""),
            "check_in": r["check_in"],
            "status": r["status"],
        }
        for r in rows
    ]
    return {
        "date": day.isoformat(),
        "timezone": settings.timezone,
        "role": viewer.role,
        "summary": summarize(rows),
        "people": people,
        "chart": last_days_chart(day),
        "departments": department_table(rows),
    }


@router.get("/owner/employees/{employee_id}/history")
def owner_employee_history(employee_id: UUID, viewer: OwnerView) -> dict:
    employee = db.get_employee(str(employee_id))
    if employee is None:
        raise api_error(404, "not_found", "No such employee.")
    end = local_date(now_utc())
    start = end - timedelta(days=HISTORY_DAYS - 1)
    by_day = {r["day"]: r for r in db.employee_history(str(employee_id), start, end)}
    days = []
    for i in range(HISTORY_DAYS):
        d = (start + timedelta(days=i)).isoformat()
        r = by_day.get(d, {})
        days.append(
            {
                "date": d,
                "check_in": r.get("check_in"),
                "status": r.get("status") or "not_arrived",
            }
        )
    return {
        "employee": {
            "id": employee["id"],
            "full_name": employee["full_name"],
            "department": employee["department"],
            "position": employee["position"],
            "phone": employee.get("phone") if viewer.is_owner else None,
            "is_sample": employee["is_sample"],
            "registered_at": employee.get("created_at"),
            "expires_at": employee.get("expires_at"),
        },
        "days": days,
    }


# ---------------------------------------------------------------------------
# AI assistant (read-only; owner and demo viewer)
# ---------------------------------------------------------------------------

ASSISTANT_PER_MINUTE = 5
ASSISTANT_PER_DAY_DEMO = 20
ASSISTANT_PER_DAY_TOTAL = 300
DAY = 24 * 3600


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[ChatMessage] = Field(default_factory=list, max_length=40)


@router.post("/owner/assistant")
def owner_assistant(body: AssistantQuestion, viewer: OwnerView) -> dict:
    """Answer a question about attendance using read-only tools."""
    if not settings.assistant_configured:
        raise api_error(503, "assistant_not_configured", "The AI assistant isn't set up yet.")
    question = " ".join(body.question.split())
    if not question:
        raise api_error(422, "invalid_field", "Please type a question.")
    limit_msg = "You've asked a lot of questions. Please wait a while and try again."
    if not db.hit_rate_limit(f"assistant_min:{viewer.subject}", 60, ASSISTANT_PER_MINUTE):
        raise api_error(429, "too_many_requests", "Please wait a minute before asking again.")
    if not viewer.is_owner and not db.hit_rate_limit(
        f"assistant_day:{viewer.subject}", DAY, ASSISTANT_PER_DAY_DEMO
    ):
        raise api_error(429, "too_many_requests", limit_msg)
    if not db.hit_rate_limit("assistant_all", DAY, ASSISTANT_PER_DAY_TOTAL):
        raise api_error(
            429, "too_many_requests", "The assistant is resting for today. Try tomorrow."
        )
    try:
        return agent.ask(question, [m.model_dump() for m in body.history])
    except llm.AssistantUnavailable as exc:
        raise api_error(
            503, "assistant_unavailable", "The AI is busy right now. Please try again in a minute."
        ) from exc


# ---------------------------------------------------------------------------
# Owner-only actions
# ---------------------------------------------------------------------------


@router.delete("/owner/employees/{employee_id}")
def owner_delete_employee(employee_id: UUID, viewer: Owner) -> dict:
    """Remove one employee (face data, info, attendance, thumbnail)."""
    employee = db.get_employee(str(employee_id))
    if employee is None:
        raise api_error(404, "not_found", "No such employee.")
    if employee.get("is_sample"):
        raise api_error(422, "sample_employee", "Sample employees can't be deleted.")
    db.delete_employee(str(employee_id))
    return {"deleted": True}


@router.delete("/owner/wipe")
def owner_wipe(viewer: Owner) -> dict:
    """Delete every real (registered) user. Sample employees stay."""
    return {"deleted_count": db.wipe_real_employees()}


# ---------------------------------------------------------------------------
# Daily cleanup (Vercel schedule calls this with Authorization: Bearer CRON_SECRET)
# ---------------------------------------------------------------------------


@router.get("/cron/cleanup")
def cron_cleanup(authorization: Annotated[str | None, Header()] = None) -> dict:
    expected = f"Bearer {settings.cron_secret}"
    if not settings.cron_secret or not hmac.compare_digest(authorization or "", expected):
        raise api_error(401, "not_signed_in", "Missing or wrong cron secret.")
    expired = db.delete_expired()
    db.delete_old_rate_limits()
    samples = sample_data.sync_sample_attendance()
    return {"expired": expired, "samples_refreshed": samples}
