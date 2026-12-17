"""App settings, read from environment variables (and backend/.env when running locally)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _supabase_url(value: str) -> str:
    """Accept the URL with or without a trailing /rest/v1/ (the Data API page shows it that way)."""
    url = value.strip().rstrip("/")
    if url.endswith("/rest/v1"):
        url = url[: -len("/rest/v1")]
    return url


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    # Supabase
    supabase_url: str = _supabase_url(os.getenv("SUPABASE_URL", ""))
    supabase_service_role_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

    # Owner sign-in and secrets (used from step 6)
    owner_emails: list[str] = field(
        default_factory=lambda: [e.lower() for e in _list(os.getenv("OWNER_EMAILS", ""))]
    )
    cron_secret: str = os.getenv("CRON_SECRET", "")
    token_secret: str = os.getenv("TOKEN_SECRET", "")

    # Attendance rules
    timezone: str = os.getenv("TIMEZONE", "Asia/Bangkok")
    work_start: str = os.getenv("WORK_START", "09:00")
    grace_minutes: int = int(os.getenv("GRACE_MINUTES", "10"))

    # Face matching
    match_threshold: float = float(os.getenv("MATCH_THRESHOLD", "0.363"))

    # Public-demo limits
    retention_days: int = int(os.getenv("RETENTION_DAYS", "7"))
    max_employees: int = int(os.getenv("MAX_EMPLOYEES", "200"))

    # AI assistant (step 13). Groq first; the backup runs on OpenRouter if its key is set,
    # otherwise on Groq with a smaller model.
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    assistant_model: str = os.getenv("ASSISTANT_MODEL") or "openai/gpt-oss-120b"
    assistant_fallback_model: str = os.getenv("ASSISTANT_FALLBACK_MODEL") or "openai/gpt-oss-20b"

    allowed_origins: list[str] = field(
        default_factory=lambda: _list(os.getenv("ALLOWED_ORIGINS", "http://localhost:3000"))
    )

    models_dir: Path = BASE_DIR / "models"

    @property
    def assistant_configured(self) -> bool:
        return bool(self.groq_api_key or self.openrouter_api_key)

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)


settings = Settings()
