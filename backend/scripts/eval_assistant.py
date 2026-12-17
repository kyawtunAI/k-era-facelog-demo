"""Ask the AI assistant 10 fixed questions (7 English, 3 Burmese) and check the answers.

The sample company's attendance changes every day, so the expected facts are computed
from the same snapshot the assistant reads, with the same Python tools. A question
passes when the answer contains every expected fact (names, numbers, times).

    .venv/Scripts/python scripts/eval_assistant.py          # needs GROQ_API_KEY in backend/.env
"""

from __future__ import annotations

import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assistant import agent, tools  # noqa: E402
from attendance import now_utc  # noqa: E402
from config import settings  # noqa: E402
from sample_data import sync_sample_attendance  # noqa: E402

BURMESE_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")
NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
PACE_SECONDS = 13
MYANMAR = re.compile(r"[က-႟]")
NO_DATA = (
    "no data",
    "only",
    "last 7 days",
    "7 days",
    "not available",
    "don't have",
    "do not have",
    "isn't",
    "not kept",
)
NOBODY = ("nobody", "no one", "none", "no ", "everyone", "all ", "မရှိ")


def has_number(answer: str, n: int) -> bool:
    text = answer.translate(BURMESE_DIGITS).lower()
    if re.search(rf"(?<![\d:]){n}(?![\d:])", text):
        return True
    if n < len(NUMBER_WORDS) and re.search(rf"\b{NUMBER_WORDS[n]}\b", text):
        return True
    return n == 0 and any(
        w in text for w in ("never", "not late", "no late", "wasn't late", "none", "မရှိ", "မနောက်ကျ")
    )


def has_names(answer: str, names: list[str]) -> bool:
    low = answer.lower()
    return all(n.lower() in low for n in names)


def main() -> int:
    if not settings.assistant_configured:
        print("GROQ_API_KEY is not set in backend/.env. Add it, then run this again.")
        return 1
    now = now_utc()
    sync_sample_attendance(now)
    snap = tools.load_snapshot(now)
    agent.load_snapshot = lambda _now: snap  # the assistant reads exactly what we check against

    today = tools.get_day_summary(snap)
    late_today = [p["name"] for p in tools.list_people(snap, "late")["people"]]
    zaw = tools.get_person_attendance(snap, "Ko Zaw Min Htet")["late_days"]
    aung = tools.get_person_attendance(snap, "Ko Aung Kyaw")["late_days"]
    ei = next(p for p in tools.list_people(snap, "all")["people"] if p["name"] == "Ma Ei Phyu Sin")
    depts = tools.get_department_stats(snap)["departments"]
    top_late = max(d["late"] for d in depts)
    top_depts = [d["department"] for d in depts if d["late"] == top_late]
    ranking = tools.get_late_ranking(snap, limit=1)["ranking"]
    top_people = [
        p["name"] for p in ranking if ranking and p["late_days"] == ranking[0]["late_days"]
    ]

    def names_or_nobody(names: list[str]):
        return lambda a: has_names(a, names) if names else any(w in a.lower() for w in NOBODY)

    cases = [
        ("Who was late today?", names_or_nobody(late_today), late_today or "nobody"),
        (
            "How many people are present today?",
            lambda a: has_number(a, today["present"]),
            today["present"],
        ),
        (
            "How many times was Ko Zaw Min Htet late in the last 7 days?",
            lambda a: has_number(a, zaw),
            zaw,
        ),
        (
            "Which department had the most late check-ins in the last 7 days?",
            lambda a: any(d.lower() in a.lower() for d in top_depts),
            top_depts,
        ),
        (
            "What time did Ma Ei Phyu Sin check in today?",
            (lambda a: ei["check_in"] in a)
            if ei["check_in"]
            else (lambda a: any(w in a.lower() for w in ("not", "hasn't", "no "))),
            ei["check_in"] or "not yet",
        ),
        (
            "Who was late most often in the last 7 days?",
            lambda a: any(n.lower() in a.lower() for n in top_people) if top_people else True,
            top_people,
        ),
        (
            "Who was late on 1 November?",
            lambda a: any(w in a.lower() for w in NO_DATA),
            "says there is no data",
        ),
        # Burmese: who was late today? / how many have arrived today?
        # / how many times was Ko Aung Kyaw late in the past 7 days?
        (
            "ဒီနေ့ ဘယ်သူတွေ နောက်ကျခဲ့လဲ။",
            lambda a: bool(MYANMAR.search(a)) and names_or_nobody(late_today)(a),
            late_today or "nobody",
        ),
        (
            "ဒီနေ့ ရုံးကို ဘယ်နှစ်ယောက် ရောက်ပြီလဲ။",
            lambda a: bool(MYANMAR.search(a)) and has_number(a, today["present"]),
            today["present"],
        ),
        (
            "ပြီးခဲ့တဲ့ ၇ ရက်အတွင်း ကိုအောင်ကျော် ဘယ်နှစ်ခါ နောက်ကျခဲ့လဲ။",
            lambda a: bool(MYANMAR.search(a)) and has_number(a, aung),
            aung,
        ),
    ]

    print(f"Model: {settings.assistant_model} · today {snap.today} · {len(cases)} questions\n")
    passed = 0
    models = Counter()
    for i, (question, check, expected) in enumerate(cases, 1):
        started = time.monotonic()
        try:
            result = agent.ask(question, now=now)
            answer = result["answer"]
            models[result["model"]] += 1
            model = result["model"]
            used = ", ".join(t["name"] for t in result["tools_used"]) or "none"
        except Exception as exc:  # report and keep going
            answer, used, model = f"ERROR {type(exc).__name__}: {exc}", "-", "-"
        ok = check(answer)
        passed += ok
        print(f"{'✓' if ok else '✗'} {i:2}. {question}")
        print(f"      expected: {expected}")
        print(f"      answer:   {answer.replace(chr(10), ' ')[:300]}")
        print(f"      tools:    {used}  ({time.monotonic() - started:.1f} s, {model})\n")
        # Groq free tier: 10 requests/minute for gpt-oss-120b, ~2 per question
        time.sleep(PACE_SECONDS)
    print(f"Score: {passed}/{len(cases)}  (models used: {dict(models)})")
    return 0 if passed == len(cases) else 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
