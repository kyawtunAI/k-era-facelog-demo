"""End-to-end check of the data layer against the real Supabase project (step 5).

Creates a temporary test employee from a public-domain test photo, matches it,
records attendance, reads the dashboard view and signed photo URL, then deletes
everything and confirms nothing is left. Always cleans up, even on failure.

Usage (from backend/):  .venv\\Scripts\\python scripts\\try_db.py
"""

import sys
import urllib.request
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
import face_service as fs  # noqa: E402
from attendance import decide, local_date, now_utc  # noqa: E402

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
failures = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += 0 if ok else 1
    print(f"{'✓' if ok else '✗'} {label}" + (f"  ({detail})" if detail else ""))


def frames_of(name: str) -> list[bytes]:
    img = cv2.imread(str(FIXTURES / f"{name}.jpg"))
    h, w = img.shape[:2]
    shifted = cv2.warpAffine(img, np.float32([[1, 0, 6], [0, 1, 4]]), (w, h), borderMode=1)
    return [cv2.imencode(".jpg", x)[1].tobytes() for x in (img, shifted)]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    face = fs.process_frames(frames_of("meir_a"))
    other_same = fs.process_frames(frames_of("meir_b")).embedding
    stranger = fs.process_frames(frames_of("chawla")).embedding

    emp = db.create_employee(
        {"full_name": "Test Person (try_db)", "department": "Engineering", "position": "Tester"},
        face.embedding,
        face.thumbnail_jpeg,
    )
    emp_id = emp["id"]
    check("create employee + upload thumbnail", bool(emp_id), emp_id[:8])
    try:
        match = db.find_match(other_same)
        check(
            "another photo of the same person matches",
            bool(match and match["id"] == emp_id),
            f"similarity {match['similarity']:.3f}" if match else "no match",
        )
        check("a different person does not match", db.find_match(stranger) is None)

        now = now_utc()
        today = local_date(now)
        d1 = decide(None, now)
        db.add_attendance(emp_id, d1.action, d1.status, 0.9, at=now)
        check("first scan → check-in", d1.action == "check_in", d1.status)

        last = db.last_event_on(emp_id, today)
        check(
            "last event today is read back", last is not None and last["event_type"] == "check_in"
        )

        d2 = decide(now, now + timedelta(seconds=20))
        check("scan 20 s later → cooldown (nothing saved)", d2.action == "cooldown")

        later = now + timedelta(minutes=2)
        d3 = decide(now, later)
        db.add_attendance(emp_id, d3.action, None, 0.9, at=later)
        check("scan 2 min later → check-out", d3.action == "check_out")

        row = next((r for r in db.day_overview(today) if r["employee_id"] == emp_id), None)
        check(
            "today's overview shows check-in and check-out",
            bool(row and row["check_in"] and row["check_out"] and row["status"] == d1.status),
            row["status"] if row else "missing",
        )

        url = db.photo_urls([emp["photo_path"]]).get(emp["photo_path"])
        body = urllib.request.urlopen(url, timeout=15).read() if url else b""
        check("signed thumbnail URL returns the JPEG", body[:2] == b"\xff\xd8", f"{len(body)} B")

        check("rate limit allows first hit", db.hit_rate_limit("try_db:test", 60, 1))
        check("rate limit blocks second hit", not db.hit_rate_limit("try_db:test", 60, 1))
    finally:
        deleted = db.delete_employee(emp_id)
        check("delete employee", deleted)

    client = db.get_client()
    left_rows = client.table("employees").select("id").eq("id", emp_id).execute().data
    left_att = client.table("attendance").select("id").eq("employee_id", emp_id).execute().data
    left_files = client.storage.from_(db.BUCKET).list("", {"search": emp_id})
    check("nothing left: employee row", not left_rows)
    check("nothing left: attendance (cascade)", not left_att)
    check("nothing left: thumbnail file", not left_files)

    print("\nAll good ✅" if failures == 0 else f"\n{failures} check(s) failed ❌")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
