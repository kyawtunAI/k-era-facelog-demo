"""K-Era FaceLog demo API (FastAPI). Vercel uses `app` from this file as the entrypoint."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import db
from auth import Viewer, issue_demo_token, require_owner, require_owner_view
from config import settings
from face_service import models_ok
from security import api_error, ip_key, rate_limit

VERSION = "0.2.0"

app = FastAPI(title="K-Era FaceLog Demo API", version=VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

OwnerView = Annotated[Viewer, Depends(require_owner_view)]
Owner = Annotated[Viewer, Depends(require_owner)]


@app.get("/api/health")
def health() -> dict:
    models = models_ok()
    supabase = db.ping()
    return {
        "ok": models and supabase,
        "models": models,
        "supabase": supabase,
        "version": VERSION,
    }


# ---------------------------------------------------------------------------
# Owner view: sign-in helpers
# ---------------------------------------------------------------------------


@app.post("/api/owner/demo-session")
def demo_session(request: Request) -> dict:
    """'Try owner view': a 2-hour read-only session, no account needed."""
    rate_limit("demo_session", ip_key(request), 3600, 10)
    token, expires = issue_demo_token()
    return {"token": token, "role": "demo_viewer", "expires_at": expires.isoformat()}


@app.get("/api/owner/me")
def owner_me(viewer: OwnerView) -> dict:
    return {"role": viewer.role, "email": viewer.email}


@app.delete("/api/owner/employees/{employee_id}")
def owner_delete_employee(employee_id: UUID, viewer: Owner) -> dict:
    """Owner only: remove one employee (face data, info, attendance, thumbnail)."""
    if not db.delete_employee(str(employee_id)):
        raise api_error(404, "not_found", "No such employee.")
    return {"deleted": True}
