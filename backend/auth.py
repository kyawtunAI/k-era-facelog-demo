"""Who is calling the owner view.

Two kinds of bearer token are accepted:

  owner        A Supabase Auth access token (ES256, verified with the project's public
               JWKS). The email must be listed in OWNER_EMAILS.
  demo_viewer  A token this backend issues from the "Try owner view" button (HS256,
               signed with TOKEN_SECRET, valid 2 hours). Can view and use the AI, never delete.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Annotated, Literal

import jwt
from fastapi import Depends, Header

from attendance import now_utc
from config import settings
from security import api_error

DEMO_ISSUER = "k-era-facelog-demo"
DEMO_AUDIENCE = "owner-view"
DEMO_TTL = timedelta(hours=2)

Role = Literal["owner", "demo_viewer"]


@dataclass(frozen=True)
class Viewer:
    role: Role
    subject: str  # Supabase user id, or a random id for demo sessions
    email: str | None = None

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


# ---------------------------------------------------------------------------
# Demo viewer tokens
# ---------------------------------------------------------------------------


def issue_demo_token(now: datetime | None = None) -> tuple[str, datetime]:
    if not settings.token_secret:
        raise api_error(503, "not_configured", "TOKEN_SECRET is not set")
    issued = now or now_utc()
    expires = issued + DEMO_TTL
    claims = {
        "iss": DEMO_ISSUER,
        "aud": DEMO_AUDIENCE,
        "sub": f"demo-{uuid.uuid4().hex[:12]}",
        "role": "demo_viewer",
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(claims, settings.token_secret, algorithm="HS256"), expires


def _verify_demo(token: str) -> Viewer:
    claims = jwt.decode(
        token,
        settings.token_secret,
        algorithms=["HS256"],
        issuer=DEMO_ISSUER,
        audience=DEMO_AUDIENCE,
        options={"require": ["exp", "sub"]},
    )
    return Viewer(role="demo_viewer", subject=claims["sub"])


# ---------------------------------------------------------------------------
# Supabase owner tokens
# ---------------------------------------------------------------------------


def supabase_issuer() -> str:
    return f"{settings.supabase_url}/auth/v1"


@lru_cache(maxsize=1)
def jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{supabase_issuer()}/.well-known/jwks.json", lifespan=3600)


def _verify_supabase(token: str) -> Viewer:
    key = jwks_client().get_signing_key_from_jwt(token).key
    claims = jwt.decode(
        token,
        key,
        algorithms=["ES256", "RS256"],
        audience="authenticated",
        issuer=supabase_issuer(),
        options={"require": ["exp", "sub"]},
    )
    email = (claims.get("email") or "").lower()
    if not email or email not in settings.owner_emails:
        raise api_error(403, "forbidden", "This account is not an owner of this company.")
    return Viewer(role="owner", subject=claims["sub"], email=email)


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------


def viewer_from_token(token: str) -> Viewer:
    try:
        unverified = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise api_error(401, "not_signed_in", "Invalid session. Please sign in again.") from None
    try:
        if unverified.get("iss") == DEMO_ISSUER:
            return _verify_demo(token)
        return _verify_supabase(token)
    except jwt.ExpiredSignatureError:
        raise api_error(401, "not_signed_in", "Session expired. Please sign in again.") from None
    except jwt.PyJWTError:
        raise api_error(401, "not_signed_in", "Invalid session. Please sign in again.") from None


def require_owner_view(authorization: Annotated[str | None, Header()] = None) -> Viewer:
    """Owner or demo viewer."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise api_error(401, "not_signed_in", "Please sign in.")
    return viewer_from_token(authorization[7:].strip())


def require_owner(viewer: Annotated[Viewer, Depends(require_owner_view)]) -> Viewer:
    """Real owner only (demo viewers get 403)."""
    if not viewer.is_owner:
        raise api_error(403, "forbidden", "Demo viewers can't do this. Sign in as the owner.")
    return viewer
