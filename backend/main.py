"""K-Era FaceLog demo API (FastAPI). Vercel uses `app` from this file as the entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import db
from config import settings
from face_service import models_ok

VERSION = "0.1.0"

app = FastAPI(title="K-Era FaceLog Demo API", version=VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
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
