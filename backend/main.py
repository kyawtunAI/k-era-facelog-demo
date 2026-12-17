"""K-Era FaceLog demo API (FastAPI). Vercel uses `app` from this file as the entrypoint."""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import db
import routes_owner
import routes_public
from config import settings
from face_service import models_ok
from security import MESSAGES

VERSION = "0.4.0"

# Interactive API docs only when running locally (Vercel sets VERCEL=1).
_local = not os.getenv("VERCEL")
app = FastAPI(
    title="K-Era FaceLog Demo API",
    version=VERSION,
    docs_url="/docs" if _local else None,
    redoc_url=None,
    openapi_url="/openapi.json" if _local else None,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    # JSON only: nothing here should ever run scripts or be framed
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if os.getenv("VERCEL") or request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    # attendance and owner data change and are private: never cache
    if request.url.path.startswith(("/api/owner", "/api/me", "/api/attendance", "/api/scan")):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Same error shape as everything else, without echoing the uploaded data back."""
    first = exc.errors()[0] if exc.errors() else {}
    field = str(first.get("loc", ["", "field"])[-1])
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "reason": "invalid_field",
                "message": f"Missing or invalid field: {field}.",
                "field": field,
            }
        },
    )


@app.exception_handler(db.DbError)
async def db_error(request: Request, exc: db.DbError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": {"reason": exc.reason, "message": MESSAGES.get(exc.reason, "Database error.")}
        },
    )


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


app.include_router(routes_public.router)
app.include_router(routes_owner.router)
