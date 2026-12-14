"""K-Era FaceLog demo API (FastAPI). Vercel uses `app` from this file as the entrypoint."""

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

VERSION = "0.3.0"

app = FastAPI(title="K-Era FaceLog Demo API", version=VERSION)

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
