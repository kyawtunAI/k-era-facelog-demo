"""Create the 'Golden Lotus Trading' sample employees and bring their last 7 days of
attendance up to now. Safe to run any number of times.

Usage (from backend/):  .venv\\Scripts\\python scripts\\seed_sample.py
"""

import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from attendance import local_date, now_utc  # noqa: E402
from sample_data import WINDOW_DAYS, sync_sample_attendance  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    result = sync_sample_attendance()
    print(
        f"sample people: {result['sample_people']} · inserted events: {result['inserted']} · "
        f"removed old events: {result['deleted_old']}"
    )

    today = local_date(now_utc())
    rows = [
        r for r in db.daily_rows(today - timedelta(days=WINDOW_DAYS - 1), today) if r["is_sample"]
    ]
    print("\nday         weekday  present  on time  late  checked out")
    for offset in range(WINDOW_DAYS):
        day = today - timedelta(days=WINDOW_DAYS - 1 - offset)
        day_rows = [r for r in rows if r["day"] == day.isoformat()]
        status = Counter(r["status"] for r in day_rows)
        out = sum(1 for r in day_rows if r["check_out"])
        print(
            f"{day}  {day.strftime('%a'):7}  {len(day_rows):7}  {status['on_time']:7}  "
            f"{status['late']:4}  {out:11}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
