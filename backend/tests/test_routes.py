"""API routes end to end with real face models and an in-memory stand-in for the database."""

from __future__ import annotations

import dataclasses
import uuid
from datetime import UTC, date, datetime, timedelta

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import auth
import db
import face_service as fs
import main
import routes_owner
import routes_public
import sample_data
import security
from attendance import local_date, now_utc
from tests.test_face_service import jpeg, live_like, load

client = TestClient(main.app)
TEST_SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"
CRON = "test-cron-secret"
FORM = {"full_name": "  Ko   Test ", "department": "Engineering", "consent": "true"}


class FakeDb:
    """Just enough of db.py, kept in memory."""

    def __init__(self):
        self.employees: dict[str, dict] = {}
        self.events: list[dict] = []
        self.allow = True

    def find_match(self, embedding, min_similarity=None):
        best = None
        for e in self.employees.values():
            if e["is_sample"]:
                continue
            sim = fs.similarity(embedding, e["vec"])
            if sim >= fs.settings.match_threshold and (best is None or sim > best[0]):
                best = (sim, e)
        return None if best is None else {**best[1], "similarity": best[0]}

    def create_employee(self, info, embedding, thumbnail_jpeg):
        assert thumbnail_jpeg[:2] == b"\xff\xd8"
        emp_id = str(uuid.uuid4())
        self.employees[emp_id] = {
            "id": emp_id,
            **info,
            "is_sample": False,
            "photo_path": f"{emp_id}.jpg",
            "vec": embedding,
            "expires_at": (now_utc() + timedelta(days=7)).isoformat(),
        }
        return self.employees[emp_id]

    def get_employee(self, emp_id):
        return self.employees.get(emp_id)

    def delete_employee(self, emp_id):
        self.events = [e for e in self.events if e["employee_id"] != emp_id]
        return self.employees.pop(emp_id, None) is not None

    def wipe_real_employees(self):
        real = [k for k, e in self.employees.items() if not e["is_sample"]]
        for k in real:
            self.delete_employee(k)
        return len(real)

    def check_in_on(self, emp_id, day):
        mine = [e for e in self.events if e["employee_id"] == emp_id]
        return mine[0] if mine else None

    def add_check_in(self, emp_id, status, similarity, at=None):
        row = {
            "employee_id": emp_id,
            "event_type": "check_in",
            "status": status,
            "created_at": (at or now_utc()).isoformat(),
        }
        self.events.append(row)
        return row

    def day_overview(self, day):
        rows = []
        for e in self.employees.values():
            mine = [ev for ev in self.events if ev["employee_id"] == e["id"]]
            ins = [ev for ev in mine if ev["event_type"] == "check_in"]
            rows.append(
                {
                    "employee_id": e["id"],
                    "full_name": e["full_name"],
                    "department": e["department"],
                    "position": e.get("position"),
                    "is_sample": e["is_sample"],
                    "photo_path": e["photo_path"],
                    "check_in": ins[0]["created_at"] if ins else None,
                    "status": ins[0]["status"] if ins else "not_arrived",
                }
            )
        return rows

    def list_employees(self):
        return list(self.employees.values())

    def daily_rows(self, start, end=None):
        return []

    def employee_history(self, emp_id, start, end):
        return []

    def photo_urls(self, paths):
        return {p: f"https://signed.example/{p}" for p in paths}

    def delete_expired(self):
        return 0

    def delete_old_rate_limits(self):
        pass

    def hit_rate_limit(self, key, window, max_hits):
        return self.allow


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fdb = FakeDb()
    for name in dir(fdb):
        if not name.startswith("_") and callable(getattr(fdb, name)):
            monkeypatch.setattr(db, name, getattr(fdb, name))
    monkeypatch.setattr(sample_data, "sync_sample_attendance", lambda *a, **k: {"inserted": 0})
    for module in (auth, routes_public, routes_owner, security):
        replaced = dataclasses.replace(
            module.settings, token_secret=TEST_SECRET, cron_secret=CRON, owner_emails=[]
        )
        monkeypatch.setattr(module, "settings", replaced)
    return fdb


def files(frames: list[bytes]) -> list[tuple]:
    return [("frames", (f"f{i}.jpg", f, "image/jpeg")) for i, f in enumerate(frames)]


def register_frames(name: str = "meir_a") -> list[bytes]:
    """Front, shifted and mirrored: enough head 'movement' for the liveness check."""
    img = load(name)
    return live_like(img)[:2] + [jpeg(cv2.flip(img, 1))]


def register(name: str = "meir_a", **form) -> dict:
    res = client.post("/api/register", data={**FORM, **form}, files=files(register_frames(name)))
    assert res.status_code == 200, res.json()
    return res.json()


def reason(res) -> str:
    return res.json()["detail"]["reason"]


def demo_headers() -> dict:
    token = client.post("/api/owner/demo-session").json()["token"]
    return {"Authorization": f"Bearer {token}"}


# --- config --------------------------------------------------------------------


def test_config_lists_departments():
    body = client.get("/api/config").json()
    assert "Engineering" in body["departments"]
    assert body["timezone"] == "Asia/Bangkok"


# --- faces/check and register --------------------------------------------------------


def test_check_accepts_live_face():
    res = client.post("/api/faces/check", files=files(register_frames()))
    assert res.json() == {"ok": True}


def test_check_needs_head_movement():
    res = client.post("/api/faces/check", files=files(live_like(load("meir_a"))))
    assert res.status_code == 422
    assert reason(res) == "no_head_movement"
    assert "turn" in res.json()["detail"]["message"]


def test_check_rejects_too_few_frames():
    res = client.post("/api/faces/check", files=files(register_frames()[:2]))
    assert reason(res) == "bad_frame_count"


def test_check_rejects_large_frame():
    big = register_frames()[:2] + [b"\xff\xd8" + b"0" * (fs.MAX_FRAME_BYTES + 10)]
    res = client.post("/api/faces/check", files=files(big))
    assert res.status_code == 413


def test_check_rejects_group_photo():
    group = jpeg(load("group"))
    res = client.post("/api/faces/check", files=files([group] * 3))
    assert reason(res) in ("multiple_faces", "frames_identical")


def test_register_saves_cleaned_info(fake):
    body = register(position="Engineer", phone="09 123 456 789")
    assert body["employee"]["full_name"] == "Ko Test"
    assert "phone" not in body["employee"]
    assert len(fake.employees) == 1


def test_register_needs_consent():
    res = client.post(
        "/api/register", data={**FORM, "consent": "false"}, files=files(register_frames())
    )
    assert reason(res) == "consent_required"


@pytest.mark.parametrize(
    "form, field",
    [
        ({"full_name": "  "}, "full name"),
        ({"full_name": "x" * 81}, "full name"),
        ({"department": "Space"}, "department"),
        ({"phone": "call me"}, "phone"),
    ],
)
def test_register_validates_form(form, field):
    res = client.post("/api/register", data={**FORM, **form}, files=files(register_frames()))
    assert res.status_code == 422
    assert res.json()["detail"]["field"] == field


def test_register_missing_field_has_friendly_shape():
    res = client.post("/api/register", data={"consent": "true"}, files=files(register_frames()))
    assert res.status_code == 422
    assert reason(res) == "invalid_field"


def test_register_same_face_twice_is_duplicate():
    register()
    res = client.post("/api/register", data=FORM, files=files(register_frames()))
    assert res.status_code == 409
    assert res.json()["detail"]["duplicate_of"] == "Ko Test"


def test_register_when_demo_full(monkeypatch):
    def full(*a):
        raise db.DbError("too_many_employees")

    monkeypatch.setattr(db, "create_employee", full)
    res = client.post("/api/register", data=FORM, files=files(register_frames()))
    assert res.status_code == 503
    assert reason(res) == "too_many_employees"


def test_rate_limited(fake):
    fake.allow = False
    res = client.post("/api/faces/check", files=files(register_frames()))
    assert res.status_code == 429
    assert reason(res) == "too_many_requests"


# --- scan ------------------------------------------------------------------------


def test_scan_unknown_face():
    register("meir_a")
    res = client.post("/api/scan", files=files(live_like(load("chawla"))[:2]))
    assert res.json()["matched"] is False
    assert res.json()["reason"] == "unknown_face"


def test_scan_check_in_then_already_checked_in(fake, monkeypatch):
    register("meir_a")
    scan = files(live_like(load("meir_b"))[:2])  # a different photo of the same person

    morning = datetime(2026, 12, 15, 1, 55, tzinfo=UTC)  # 08:55 in Bangkok
    monkeypatch.setattr(routes_public, "now_utc", lambda: morning)
    first = client.post("/api/scan", files=scan).json()
    assert first["matched"] and first["already_checked_in"] is False
    assert first["status"] == "on_time"
    assert first["employee"]["full_name"] == "Ko Test"

    later = morning + timedelta(hours=8)  # 16:55, same day
    monkeypatch.setattr(routes_public, "now_utc", lambda: later)
    again = client.post("/api/scan", files=scan).json()
    assert again["already_checked_in"] is True
    assert again["time"] == first["time"] and again["status"] == first["status"]
    assert len(fake.events) == 1  # nothing new recorded


def test_scan_needs_two_frames():
    res = client.post("/api/scan", files=files(live_like(load("meir_b"))[:1]))
    assert reason(res) == "bad_frame_count"


# --- public list -------------------------------------------------------------------


def test_today_list_hides_private_fields():
    register(phone="09123456")
    body = client.get("/api/attendance/today").json()
    assert body["summary"]["registered"] == 1
    row = body["rows"][0]
    assert set(row) == {"full_name", "department", "check_in", "status", "is_sample"}


# --- remove my data ----------------------------------------------------------------


def test_identify_then_delete_me(fake):
    register("meir_a")
    res = client.post("/api/me/identify", files=files(live_like(load("meir_b"))[:2]))
    assert res.json()["employee"]["full_name"] == "Ko Test"
    token = res.json()["delete_token"]
    assert client.request("DELETE", "/api/me", json={"delete_token": token}).json() == {
        "deleted": True
    }
    assert fake.employees == {}


def test_identify_stranger_is_404():
    register("meir_a")
    res = client.post("/api/me/identify", files=files(live_like(load("chawla"))[:2]))
    assert res.status_code == 404


def test_delete_me_rejects_bad_token():
    res = client.request("DELETE", "/api/me", json={"delete_token": "nope"})
    assert res.status_code == 401


def test_delete_me_rejects_demo_token():
    """A demo-viewer token must not work as a delete token."""
    token = demo_headers()["Authorization"][7:]
    res = client.request("DELETE", "/api/me", json={"delete_token": token})
    assert res.status_code == 401


# --- owner view ------------------------------------------------------------------------


def test_dashboard_for_demo_viewer():
    register(phone="09123456")
    body = client.get("/api/owner/dashboard", headers=demo_headers()).json()
    assert body["role"] == "demo_viewer"
    assert body["summary"]["registered"] == 1
    assert body["people"][0]["photo_url"].startswith("https://signed.example/")
    assert len(body["chart"]) == 7
    assert body["departments"][0]["department"] == "Engineering"


def test_dashboard_needs_sign_in():
    assert client.get("/api/owner/dashboard").status_code == 401


def test_dashboard_rejects_future_date():
    future = (local_date(now_utc()) + timedelta(days=1)).isoformat()
    res = client.get(f"/api/owner/dashboard?date={future}", headers=demo_headers())
    assert res.status_code == 422


def test_history_hides_phone_from_demo_viewer():
    emp = register(phone="09123456")["employee"]
    body = client.get(f"/api/owner/employees/{emp['id']}/history", headers=demo_headers()).json()
    assert body["employee"]["phone"] is None
    assert len(body["days"]) == 7


def test_demo_viewer_cannot_wipe():
    assert client.delete("/api/owner/wipe", headers=demo_headers()).status_code == 403


# --- cron ------------------------------------------------------------------------------


def test_cron_needs_secret():
    assert client.get("/api/cron/cleanup").status_code == 401
    bad = {"Authorization": "Bearer wrong"}
    assert client.get("/api/cron/cleanup", headers=bad).status_code == 401


def test_cron_runs_with_secret():
    res = client.get("/api/cron/cleanup", headers={"Authorization": f"Bearer {CRON}"})
    assert res.status_code == 200
    assert res.json()["expired"] == 0


def test_numpy_vectors_are_normalized():
    """Sanity check for FakeDb: stored vectors are unit length like the real ones."""
    vec = fs.process_frames(register_frames(), min_frames=3).embedding
    assert np.isclose(np.linalg.norm(vec), 1.0, atol=1e-3)


def test_chart_counts_no_absences_on_weekends():
    register()
    chart = routes_owner.last_days_chart(date(2026, 12, 13))  # Mon 7th .. Sun 13th
    by_day = {c["date"]: c for c in chart}
    assert by_day["2026-12-11"] == {
        "date": "2026-12-11",
        "weekend": False,
        "on_time": 0,
        "late": 0,
        "absent": 1,
    }
    assert by_day["2026-12-12"]["weekend"] and by_day["2026-12-12"]["absent"] == 0
    assert by_day["2026-12-13"]["weekend"] and by_day["2026-12-13"]["absent"] == 0


def test_security_headers_and_no_store_on_private_data():
    res = client.get("/api/health")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert "no-store" not in res.headers.get("cache-control", "")
    owner = client.get("/api/owner/dashboard", headers=demo_headers())
    assert owner.headers["cache-control"] == "no-store"
