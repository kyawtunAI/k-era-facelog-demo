"""User view (public): register, scan, today's list, remove my data."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

import db
import face_service as fs
import sample_data
from attendance import decide, local_date, now_utc
from config import settings
from security import (
    DEPARTMENTS,
    MESSAGES,
    api_error,
    face_error,
    ip_key,
    rate_limit,
    read_frames,
    validate_employee_form,
)

router = APIRouter(prefix="/api")

DELETE_TOKEN_TTL = timedelta(minutes=2)
DELETE_AUDIENCE = "self-delete"
_last_sample_sync = 0.0


def public_employee(row: dict) -> dict:
    """Fields anyone may see: no phone, no photo."""
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "department": row["department"],
        "position": row.get("position"),
    }


def sync_samples_now_and_then() -> None:
    """Keep sample attendance current, at most once a minute per server instance."""
    global _last_sample_sync
    if time.monotonic() - _last_sample_sync < 60:
        return
    _last_sample_sync = time.monotonic()
    try:
        sample_data.sync_sample_attendance()
    except Exception:
        pass  # sample data is decoration; never block a real request


def summarize(rows: list[dict]) -> dict:
    present = [r for r in rows if r["status"] != "not_arrived"]
    return {
        "registered": len(rows),
        "present": len(present),
        "on_time": sum(r["status"] == "on_time" for r in rows),
        "late": sum(r["status"] == "late" for r in rows),
        "not_arrived": len(rows) - len(present),
        "checked_out": sum(1 for r in rows if r["check_out"]),
    }


Frames = Annotated[list[UploadFile], File(description="JPEG frames from the liveness video")]


@router.get("/config")
def public_config() -> dict:
    """Settings the pages need (departments, rules, time zone)."""
    return {
        "departments": DEPARTMENTS,
        "timezone": settings.timezone,
        "work_start": settings.work_start,
        "grace_minutes": settings.grace_minutes,
        "retention_days": settings.retention_days,
    }


@router.post("/faces/check")
async def faces_check(request: Request, frames: Frames) -> dict:
    """Step 1 of registering: is this a usable, live, new face?"""
    rate_limit("faces_check", ip_key(request), 3600, 30)
    data = await read_frames(frames, 3, 5)
    try:
        result = fs.process_frames(data, min_frames=3, require_pose_variation=True)
    except fs.FaceError as err:
        raise face_error(err) from None
    existing = db.find_match(result.embedding)
    if existing:
        raise api_error(409, "duplicate_face", duplicate_of=existing["full_name"])
    return {"ok": True}


@router.post("/register")
async def register(
    request: Request,
    frames: Frames,
    full_name: Annotated[str, Form()],
    department: Annotated[str, Form()],
    consent: Annotated[bool, Form()],
    position: Annotated[str | None, Form()] = None,
    phone: Annotated[str | None, Form()] = None,
) -> dict:
    """Step 2 of registering: save face + info. Frames are checked again (never trust step 1)."""
    if not consent:
        raise api_error(422, "consent_required")
    info = validate_employee_form(full_name, department, position, phone)
    rate_limit("register", ip_key(request), 3600, 5)
    data = await read_frames(frames, 3, 5)
    try:
        result = fs.process_frames(data, min_frames=3, require_pose_variation=True)
    except fs.FaceError as err:
        raise face_error(err) from None
    existing = db.find_match(result.embedding)
    if existing:
        raise api_error(409, "duplicate_face", duplicate_of=existing["full_name"])
    try:
        employee = db.create_employee(info, result.embedding, result.thumbnail_jpeg)
    except db.DbError as err:
        raise api_error(503, err.reason) from None
    return {
        "employee": public_employee(employee),
        "expires_at": employee.get("expires_at"),
    }


@router.post("/scan")
async def scan(request: Request, frames: Frames) -> dict:
    """Check in or out with a face scan."""
    rate_limit("scan", ip_key(request), 60, 10)
    data = await read_frames(frames, 2, 3)
    try:
        result = fs.process_frames(data, min_frames=2)
    except fs.FaceError as err:
        raise face_error(err) from None

    match = db.find_match(result.embedding)
    if match is None:
        return {"matched": False, "reason": "unknown_face", "message": MESSAGES["unknown_face"]}

    now = now_utc()
    last = db.last_event_on(match["id"], local_date(now))
    last_time = None if last is None else datetime.fromisoformat(last["created_at"])
    decision = decide(last_time, now)
    employee = public_employee(match)
    similarity = round(float(match["similarity"]), 3)

    if decision.action == "cooldown":
        return {
            "matched": True,
            "cooldown": True,
            "employee": employee,
            "last_event_type": last["event_type"],
            "last_time": last["created_at"],
            "similarity": similarity,
        }
    db.add_attendance(match["id"], decision.action, decision.status, similarity, at=now)
    return {
        "matched": True,
        "cooldown": False,
        "employee": employee,
        "event_type": decision.action,
        "status": decision.status,
        "time": now.isoformat(),
        "similarity": similarity,
    }


@router.get("/attendance/today")
def attendance_today() -> dict:
    """Public list: name, department, times, status. No photos, no phone numbers."""
    sync_samples_now_and_then()
    today = local_date(now_utc())
    rows = db.day_overview(today)
    public_rows = [
        {
            "full_name": r["full_name"],
            "department": r["department"],
            "check_in": r["check_in"],
            "check_out": r["check_out"],
            "status": r["status"],
            "is_sample": r["is_sample"],
        }
        for r in rows
    ]
    return {
        "date": today.isoformat(),
        "timezone": settings.timezone,
        "summary": summarize(rows),
        "rows": public_rows,
    }


# ---------------------------------------------------------------------------
# Remove my data (face-verified)
# ---------------------------------------------------------------------------


def _delete_token(employee_id: str) -> str:
    if not settings.token_secret:
        raise api_error(503, "not_configured", "TOKEN_SECRET is not set")
    now = now_utc()
    claims = {
        "aud": DELETE_AUDIENCE,
        "sub": employee_id,
        "iat": int(now.timestamp()),
        "exp": int((now + DELETE_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(claims, settings.token_secret, algorithm="HS256")


@router.post("/me/identify")
async def me_identify(request: Request, frames: Frames) -> dict:
    """Scan your face to prove who you are before deleting your data."""
    rate_limit("identify", ip_key(request), 60, 10)
    data = await read_frames(frames, 2, 3)
    try:
        result = fs.process_frames(data, min_frames=2)
    except fs.FaceError as err:
        raise face_error(err) from None
    match = db.find_match(result.embedding)
    if match is None:
        raise api_error(404, "unknown_face")
    return {"employee": public_employee(match), "delete_token": _delete_token(match["id"])}


class DeleteMe(BaseModel):
    delete_token: str


@router.delete("/me")
def delete_me(body: DeleteMe) -> dict:
    try:
        claims = jwt.decode(
            body.delete_token,
            settings.token_secret,
            algorithms=["HS256"],
            audience=DELETE_AUDIENCE,
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        raise api_error(401, "invalid_token") from None
    if not db.delete_employee(claims["sub"]):
        raise api_error(404, "not_found")
    return {"deleted": True}
