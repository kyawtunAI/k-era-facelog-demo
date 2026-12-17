"""Chat completions over OpenAI-compatible APIs: Groq first, then the backup model."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from config import settings

log = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT = httpx.Timeout(45.0, connect=10.0)
MAX_RETRY_WAIT = 4.0  # seconds; wait this long at most for a rate limit before switching model


class AssistantUnavailable(Exception):
    """Every model failed (down, rate-limited, or not configured)."""


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    key: str
    model: str


def providers() -> list[Provider]:
    found = []
    if settings.groq_api_key:
        found.append(Provider("groq", GROQ_URL, settings.groq_api_key, settings.assistant_model))
    if settings.openrouter_api_key:
        found.append(
            Provider(
                "openrouter",
                OPENROUTER_URL,
                settings.openrouter_api_key,
                settings.assistant_fallback_model,
            )
        )
    elif settings.groq_api_key and settings.assistant_fallback_model != settings.assistant_model:
        found.append(
            Provider("groq", GROQ_URL, settings.groq_api_key, settings.assistant_fallback_model)
        )
    return found


def _retry_after(r: httpx.Response) -> float | None:
    try:
        return float(r.headers.get("retry-after", ""))
    except ValueError:
        return None


def _post(p: Provider, body: dict) -> httpx.Response:
    """POST once; on a short rate limit (429 with a small retry-after), wait and retry once."""
    send = lambda: httpx.post(  # noqa: E731
        p.url,
        json={**body, "model": p.model},
        headers={"Authorization": f"Bearer {p.key}"},
        timeout=TIMEOUT,
    )
    r = send()
    wait = _retry_after(r) if r.status_code == 429 else None
    if wait is not None and wait <= MAX_RETRY_WAIT:
        time.sleep(wait + 0.2)
        r = send()
    return r


def chat(messages: list[dict], tools: list[dict] | None) -> tuple[dict, str]:
    """One completion. Returns (assistant message, model used). Tries each provider in turn."""
    body: dict = {"messages": messages, "temperature": 0, "max_tokens": 1500}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    last_error = "not configured"
    for p in providers():
        try:
            r = _post(p, body)
            if r.status_code != 200:
                last_error = f"{p.name} {p.model}: HTTP {r.status_code} {r.text[:200]}"
                log.warning("assistant model failed: %s", last_error)
                continue
            return r.json()["choices"][0]["message"], p.model
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            last_error = f"{p.name} {p.model}: {type(exc).__name__}"
            log.warning("assistant model failed: %s", last_error)
    raise AssistantUnavailable(last_error)
