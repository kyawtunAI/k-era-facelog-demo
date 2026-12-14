"""Shared request helpers: API errors with friendly messages, client IP, rate limits,
uploaded frames, and form validation."""

from __future__ import annotations

import hashlib
import re

from fastapi import HTTPException, Request, UploadFile

import db
from config import settings
from face_service import MAX_FRAME_BYTES, FaceError

DEPARTMENTS = ["Engineering", "Sales", "Marketing", "HR", "Finance", "Operations", "Other"]

MESSAGES = {
    # face checks
    "bad_frame_count": "The camera didn't send the right number of pictures. Please try again.",
    "payload_too_large": "A picture was too large. Please try again.",
    "invalid_image": "A picture couldn't be read. Please try again.",
    "no_face": "No face found. Face the camera with good light and your whole face in view.",
    "multiple_faces": "More than one face found. Make sure only you are in front of the camera.",
    "face_too_small": "Your face is too small in the picture. Move closer to the camera.",
    "frames_identical": "The pictures were all the same. Please use the live camera.",
    "no_head_movement": "We couldn't see your head turn. Turn a little more to each side.",
    "frames_different_people": "The pictures show different people. Please try again alone.",
    "thumbnail_failed": "Something went wrong saving your photo. Please try again.",
    # registration and scanning
    "duplicate_face": "This face is already registered.",
    "unknown_face": "We don't recognize this face. Please register first.",
    "too_many_employees": "The demo is full right now. Please try again later.",
    "consent_required": "Please agree to the consent statement to continue.",
    "invalid_field": "Please check the form.",
    # sessions
    "invalid_token": "This confirmation expired. Please scan your face again.",
    "not_found": "Not found.",
    "too_many_requests": "Too many tries from this network. Please wait a while and try again.",
}


def api_error(status: int, reason: str, message: str = "", **extra) -> HTTPException:
    """Errors always look like {"detail": {"reason": "...", "message": "...", ...extra}}."""
    detail = {"reason": reason, "message": message or MESSAGES.get(reason, reason), **extra}
    return HTTPException(status_code=status, detail=detail)


def face_error(err: FaceError) -> HTTPException:
    status = 413 if err.reason == "payload_too_large" else 422
    return api_error(status, err.reason)


def client_ip(request: Request) -> str:
    """The caller's IP. On Vercel the first X-Forwarded-For entry is the real client."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def ip_key(request: Request) -> str:
    """Salted hash of the IP, so raw IPs are never stored."""
    raw = f"{settings.token_secret}|{client_ip(request)}".encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def rate_limit(name: str, key: str, window_seconds: int, max_hits: int) -> None:
    """Raise 429 too_many_requests if `key` went over `max_hits` in the window."""
    if not db.hit_rate_limit(f"{name}:{key}", window_seconds, max_hits):
        raise api_error(429, "too_many_requests")


async def read_frames(files: list[UploadFile], min_count: int, max_count: int) -> list[bytes]:
    """Read uploaded frames, enforcing count and per-frame size before decoding."""
    if not (min_count <= len(files) <= max_count):
        raise api_error(422, "bad_frame_count")
    frames = []
    for f in files:
        if f.size is not None and f.size > MAX_FRAME_BYTES:
            raise api_error(413, "payload_too_large")
        data = await f.read(MAX_FRAME_BYTES + 1)
        if len(data) > MAX_FRAME_BYTES:
            raise api_error(413, "payload_too_large")
        frames.append(data)
    return frames


_PHONE = re.compile(r"^[0-9+()\-\s]{5,30}$")


def clean_text(value: str | None, field: str, max_len: int, required: bool = False) -> str | None:
    text = " ".join((value or "").split())  # trim and collapse whitespace
    if not text:
        if required:
            raise api_error(422, "invalid_field", f"Please enter your {field}.", field=field)
        return None
    if len(text) > max_len:
        raise api_error(
            422, "invalid_field", f"{field.capitalize()} is too long (max {max_len}).", field=field
        )
    return text


def validate_employee_form(
    full_name: str | None, department: str | None, position: str | None, phone: str | None
) -> dict:
    info = {
        "full_name": clean_text(full_name, "full name", 80, required=True),
        "department": clean_text(department, "department", 40, required=True),
        "position": clean_text(position, "position", 60),
        "phone": clean_text(phone, "phone", 30),
    }
    if info["department"] not in DEPARTMENTS:
        raise api_error(422, "invalid_field", "Please choose a department.", field="department")
    if info["phone"] and not _PHONE.match(info["phone"]):
        raise api_error(422, "invalid_field", "Please enter a valid phone number.", field="phone")
    return info
