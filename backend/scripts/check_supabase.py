"""Check that a Supabase project is set up correctly for K-Era FaceLog (step 2).

Usage (from backend/):  .venv\\Scripts\\python scripts\\check_supabase.py
Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from backend/.env.
Only reads, except one test hit on the rate-limit counter. Never prints keys.
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from supabase import create_client  # noqa: E402

from config import settings  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console: allow check marks
    if not settings.supabase_configured:
        print("✗ SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing in backend/.env")
        return 1

    key = settings.supabase_service_role_key
    if key.startswith("sb_publishable_"):
        print("✗ That is the publishable (public) key. Use the secret / service_role key.")
        return 1

    client = create_client(settings.supabase_url, key)
    failed = 0

    def check(name: str, fn) -> None:
        nonlocal failed
        try:
            detail = fn()
            print(f"✓ {name}" + (f"  ({detail})" if detail else ""))
        except Exception as exc:  # show the reason, keep checking the rest
            failed += 1
            print(f"✗ {name}: {str(exc)[:200]}")

    for table in ("employees", "attendance", "rate_limits", "daily_attendance"):
        check(
            f"table/view {table}",
            lambda t=table: f"{len(client.table(t).select('*').limit(5).execute().data)} rows read",
        )

    def match_face() -> str:
        vec = [random.gauss(0, 1) for _ in range(128)]
        norm = sum(v * v for v in vec) ** 0.5
        vec = [v / norm for v in vec]
        rows = client.rpc("match_face", {"query": vec, "min_similarity": 0.363}).execute().data
        return f"{len(rows)} match for a random face (expected 0)"

    check("function match_face", match_face)

    def rate_limit() -> str:
        args = {"p_key": "check:script", "p_window_seconds": 60, "p_max": 100}
        return f"returned {client.rpc('hit_rate_limit', args).execute().data}"

    check("function hit_rate_limit", rate_limit)

    def bucket() -> str:
        b = client.storage.get_bucket("faces")
        if b.public:
            raise RuntimeError("bucket 'faces' is PUBLIC; it must be private")
        return "private"

    check("storage bucket faces", bucket)

    print()
    print("All good ✅" if failed == 0 else f"{failed} check(s) failed ❌")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
