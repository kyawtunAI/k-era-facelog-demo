"""Shared request helpers: API errors, client IP, rate limits."""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, Request

import db
from config import settings


def api_error(status: int, reason: str, message: str = "") -> HTTPException:
    """Errors always look like {"detail": {"reason": "...", "message": "..."}}."""
    return HTTPException(status_code=status, detail={"reason": reason, "message": message})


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
        raise api_error(429, "too_many_requests", "Too many requests. Please wait a minute.")
