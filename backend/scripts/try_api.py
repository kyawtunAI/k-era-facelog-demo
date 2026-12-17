"""Live API check against a running backend and the real Supabase project.

Registers a test person from public-domain fixture photos, scans, checks the lists,
then removes the person with the face-verified "remove my data" flow.

  python scripts/try_api.py                      # http://localhost:8000
  python scripts/try_api.py https://...vercel.app
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import httpx

sys.stdout.reconfigure(encoding="utf-8")
FIX = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
ok_count = 0


def check(label: str, cond: bool, extra: str = "") -> None:
    global ok_count
    print(f"{'✓' if cond else '✗'} {label} {extra}".rstrip())
    if not cond:
        raise SystemExit(1)
    ok_count += 1


def jpeg(img) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def frames(name: str, mirrored: bool, still_third: bool = False) -> list[tuple]:
    img = cv2.imread(str(FIX / f"{name}.jpg"))
    h, w = img.shape[:2]
    import numpy as np

    shifted = cv2.warpAffine(img, np.float32([[1, 0, 6], [0, 1, 4]]), (w, h), borderMode=1)
    imgs = [jpeg(img), jpeg(shifted)] + ([jpeg(cv2.flip(img, 1))] if mirrored else [])
    if still_third:  # three frames, no head turn
        imgs.append(jpeg(cv2.convertScaleAbs(img, alpha=1.0, beta=20)))
    return [("frames", (f"f{i}.jpg", b, "image/jpeg")) for i, b in enumerate(imgs)]


def main() -> None:
    c = httpx.Client(base_url=BASE, timeout=60)
    check("health", c.get("/api/health").json().get("ok") is True)

    r = c.post("/api/faces/check", files=frames("meir_a", True))
    check("faces/check accepts a live face", r.status_code == 200, str(r.json()))

    r = c.post("/api/faces/check", files=frames("meir_a", False, still_third=True))
    reason = r.json()["detail"]["reason"]
    check("faces/check wants head movement", reason == "no_head_movement", reason)

    form = {"full_name": "API Test Person", "department": "Engineering", "consent": "true"}
    r = c.post("/api/register", data=form, files=frames("meir_a", True))
    check("register", r.status_code == 200, str(r.json().get("employee", r.json())))
    emp_id = r.json()["employee"]["id"]
    try:
        r = c.post("/api/register", data=form, files=frames("meir_a", True))
        check("same face again is duplicate", r.status_code == 409)

        r = c.post("/api/scan", files=frames("meir_b", False)).json()
        check("scan → check-in", r.get("already_checked_in") is False, str(r.get("status")))
        r = c.post("/api/scan", files=frames("meir_b", False)).json()
        check("scan again → already checked in", r.get("already_checked_in") is True)
        r = c.post("/api/scan", files=frames("chawla", False)).json()
        check("stranger → not matched", r.get("matched") is False)

        today = c.get("/api/attendance/today").json()
        mine = [row for row in today["rows"] if row["full_name"] == "API Test Person"]
        check("today list shows the person", len(mine) == 1 and mine[0]["check_in"] is not None)
        check("today list has no phone/photo", "phone" not in mine[0] and "photo" not in mine[0])
        check(
            "today list includes samples",
            sum(row["is_sample"] for row in today["rows"]) == 12,
            str(today["summary"]),
        )

        demo = c.post("/api/owner/demo-session").json()["token"]
        h = {"Authorization": f"Bearer {demo}"}
        dash = c.get("/api/owner/dashboard", headers=h).json()
        me = [p for p in dash["people"] if p["id"] == emp_id][0]
        check("dashboard has signed photo URL", (me["photo_url"] or "").startswith("http"))
        photo = httpx.get(me["photo_url"], timeout=30)
        check("photo URL returns a JPEG", photo.content[:2] == b"\xff\xd8")
        check("dashboard chart has 7 days", len(dash["chart"]) == 7, str(dash["chart"][-1]))
        hist = c.get(f"/api/owner/employees/{emp_id}/history", headers=h).json()
        check("history for demo viewer hides phone", hist["employee"]["phone"] is None)
        r = c.delete(f"/api/owner/employees/{emp_id}", headers=h)
        check("demo viewer cannot delete", r.status_code == 403)
        r = c.get("/api/cron/cleanup", headers={"Authorization": "Bearer wrong"})
        check("cron rejects wrong secret", r.status_code == 401)

        r = c.post("/api/me/identify", files=frames("meir_b", False)).json()
        check("identify me", r["employee"]["id"] == emp_id)
        r = c.request("DELETE", "/api/me", json={"delete_token": r["delete_token"]})
        check("delete me", r.json() == {"deleted": True})
        emp_id = None
        r = c.post("/api/scan", files=frames("meir_b", False)).json()
        check("after delete, face is unknown", r.get("matched") is False)
    finally:
        if emp_id:  # something failed: clean up directly
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            import db

            db.delete_employee(emp_id)
            print("cleaned up test person")
    print(f"\nall {ok_count} checks passed against {BASE}")


if __name__ == "__main__":
    main()
