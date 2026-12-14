"""Owner-view auth: demo tokens, Supabase owner tokens (with a test signing key), roles."""

import dataclasses
import uuid
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

import auth
import main
import routes_owner
from attendance import now_utc

client = TestClient(main.app)
OWNER = "owner@example.com"
TEST_SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    """Known secrets and owner list; a local EC key stands in for Supabase's JWKS."""
    settings = dataclasses.replace(
        auth.settings,
        token_secret=TEST_SECRET,
        owner_emails=[OWNER],
        supabase_url="https://example.supabase.co",
    )
    monkeypatch.setattr(auth, "settings", settings)
    key = ec.generate_private_key(ec.SECP256R1())

    class FakeJWKS:
        def get_signing_key_from_jwt(self, token):
            return type("K", (), {"key": key.public_key()})()

    monkeypatch.setattr(auth, "jwks_client", lambda: FakeJWKS())
    # rate limiting talks to the database; not under test here
    monkeypatch.setattr(routes_owner, "rate_limit", lambda *a, **k: None)
    return key


def supabase_token(key, email: str, expires_in=timedelta(hours=1), issuer=None) -> str:
    now = now_utc()
    claims = {
        "iss": issuer or "https://example.supabase.co/auth/v1",
        "aud": "authenticated",
        "sub": str(uuid.uuid4()),
        "email": email,
        "exp": int((now + expires_in).timestamp()),
    }
    return jwt.encode(claims, key, algorithm="ES256")


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def demo_token() -> str:
    return client.post("/api/owner/demo-session").json()["token"]


# --- who am I ---------------------------------------------------------------


def test_no_token_is_401():
    res = client.get("/api/owner/me")
    assert res.status_code == 401
    assert res.json()["detail"]["reason"] == "not_signed_in"


def test_garbage_token_is_401():
    assert client.get("/api/owner/me", headers=bearer("abc")).status_code == 401


def test_demo_session_gives_demo_viewer():
    res = client.get("/api/owner/me", headers=bearer(demo_token()))
    assert res.status_code == 200
    assert res.json() == {"role": "demo_viewer", "email": None}


def test_owner_token_gives_owner(test_settings):
    res = client.get("/api/owner/me", headers=bearer(supabase_token(test_settings, OWNER)))
    assert res.json() == {"role": "owner", "email": OWNER}


def test_owner_email_is_case_insensitive(test_settings):
    token = supabase_token(test_settings, OWNER.upper())
    assert client.get("/api/owner/me", headers=bearer(token)).json()["role"] == "owner"


def test_signed_in_but_not_owner_is_403(test_settings):
    token = supabase_token(test_settings, "someone@example.com")
    res = client.get("/api/owner/me", headers=bearer(token))
    assert res.status_code == 403
    assert res.json()["detail"]["reason"] == "forbidden"


def test_expired_owner_token_is_401(test_settings):
    token = supabase_token(test_settings, OWNER, expires_in=timedelta(minutes=-5))
    assert client.get("/api/owner/me", headers=bearer(token)).status_code == 401


def test_token_from_other_project_is_401(test_settings):
    token = supabase_token(test_settings, OWNER, issuer="https://evil.supabase.co/auth/v1")
    assert client.get("/api/owner/me", headers=bearer(token)).status_code == 401


def test_owner_token_signed_with_other_key_is_401():
    other = ec.generate_private_key(ec.SECP256R1())
    token = supabase_token(other, OWNER)
    assert client.get("/api/owner/me", headers=bearer(token)).status_code == 401


# --- demo tokens ------------------------------------------------------------


def test_tampered_demo_token_is_401():
    claims = jwt.decode(demo_token(), options={"verify_signature": False})
    claims["role"] = "owner"
    forged = jwt.encode(claims, "wrong-secret-" * 4, algorithm="HS256")
    assert client.get("/api/owner/me", headers=bearer(forged)).status_code == 401


def test_expired_demo_token_is_401():
    token, _ = auth.issue_demo_token(now=now_utc() - timedelta(hours=3))
    assert client.get("/api/owner/me", headers=bearer(token)).status_code == 401


def test_demo_token_lasts_two_hours():
    _, expires = auth.issue_demo_token(now=now_utc())
    assert timedelta(hours=1, minutes=59) < expires - now_utc() <= timedelta(hours=2)


# --- owner-only actions -------------------------------------------------------


def test_demo_viewer_cannot_delete():
    res = client.delete(f"/api/owner/employees/{uuid.uuid4()}", headers=bearer(demo_token()))
    assert res.status_code == 403


def test_owner_delete_unknown_employee_is_404(test_settings, monkeypatch):
    monkeypatch.setattr(routes_owner.db, "get_employee", lambda _id: None)
    token = supabase_token(test_settings, OWNER)
    res = client.delete(f"/api/owner/employees/{uuid.uuid4()}", headers=bearer(token))
    assert res.status_code == 404


def test_owner_can_delete(test_settings, monkeypatch):
    deleted = []
    monkeypatch.setattr(
        routes_owner.db, "get_employee", lambda _id: {"id": _id, "is_sample": False}
    )
    monkeypatch.setattr(routes_owner.db, "delete_employee", lambda _id: deleted.append(_id) or True)
    emp = str(uuid.uuid4())
    token = supabase_token(test_settings, OWNER)
    res = client.delete(f"/api/owner/employees/{emp}", headers=bearer(token))
    assert res.status_code == 200
    assert deleted == [emp]
