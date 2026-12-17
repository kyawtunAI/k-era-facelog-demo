"""The question loop: the model picks tools, Python runs them, the model phrases the answer."""

from __future__ import annotations

import json
import re
from datetime import datetime

from assistant import llm
from assistant.tools import SCHEMAS, WINDOW_DAYS, Snapshot, load_snapshot, run_tool
from attendance import now_utc, tz
from config import settings

MAX_TOOL_ROUNDS = 4
MAX_HISTORY_MESSAGES = 12  # 6 turns
MAX_TOOL_RESULT_CHARS = 6000
MYANMAR = re.compile(r"[\u1000-\u109f]")
# Models like typographic spaces and hyphens; plain ones copy, search and match names cleanly.
_PLAIN = str.maketrans(
    {"\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2007": " ", "\u2011": "-", "\u2010": "-"}
)


def plain(text: str) -> str:
    """Plain spaces and hyphens, and no **bold** markers (the chat shows text as is)."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text.translate(_PLAIN))
    return re.sub(r"^#+\s*", "", text, flags=re.M)


def system_prompt(snap: Snapshot, now: datetime) -> str:
    local = now.astimezone(tz())
    return f"""You are the attendance assistant of a small demo company, for its owner.

Now: {local:%A %d %B %Y, %H:%M} company time ({settings.timezone}). Today is {snap.today.isoformat()}.
Rules: work starts {settings.work_start}; a check-in after {settings.grace_minutes} minutes grace is late. Work days are Monday to Friday. People only check in (there is no check-out).
Data: only the last {WINDOW_DAYS} days ({snap.start.isoformat()} to {snap.today.isoformat()}). "This week" means this window unless the owner names other dates. "Absent" = no check-in on a past work day; "not arrived" = no check-in yet today.
People marked sample belong to a made-up sample company that keeps the demo from looking empty. Count them like everyone else.

How to answer:
- Use the tools for every fact. Never guess or do your own counting when a tool gives the number.
- If a tool says there is no data, or a person is not found or ambiguous, say so plainly.
- Reply in the language of the question: English, or Burmese (Myanmar script) for Burmese questions.
- Write people's names exactly as the tools return them, in English letters, also in Burmese replies. Use digits 0-9 for numbers and HH:MM times.
- Be short: one to three sentences, or a short list. Plain text: no tables, headings or bold.
- You can only read attendance. You cannot change or delete anything, and you never see faces or phone numbers. Politely decline anything else."""


def _trim_history(history: list[dict]) -> list[dict]:
    clean = [
        {"role": m["role"], "content": str(m["content"])[:2000]}
        for m in history
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    return clean[-MAX_HISTORY_MESSAGES:]


def ask(question: str, history: list[dict] | None = None, now: datetime | None = None) -> dict:
    """Answer one question. Returns {answer, tools_used, model}."""
    now = now or now_utc()
    snap = load_snapshot(now)
    messages: list[dict] = [
        {"role": "system", "content": system_prompt(snap, now)},
        *_trim_history(history or []),
        {"role": "user", "content": question},
    ]
    if MYANMAR.search(question):
        messages.insert(
            -1,
            {
                "role": "system",
                "content": "The next question is in Burmese. Write the whole answer in Burmese "
                "(Myanmar script), keeping people's names in English letters.",
            },
        )
    tools_used: list[dict] = []
    model = ""
    for round_no in range(MAX_TOOL_ROUNDS + 1):
        # last round: no tools, so the model must answer with what it has
        msg, model = llm.chat(messages, SCHEMAS if round_no < MAX_TOOL_ROUNDS else None)
        calls = msg.get("tool_calls") or []
        if not calls:
            answer = plain(msg.get("content") or "").strip()
            return {
                "answer": answer or "Sorry, I couldn't find an answer to that.",
                "tools_used": tools_used,
                "model": model,
            }
        messages.append(
            {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls}
        )
        for call in calls:
            fn = call.get("function") or {}
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = {}
            result = run_tool(snap, name, args)
            tools_used.append({"name": name, "arguments": args})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", name),
                    "content": json.dumps(result, ensure_ascii=False)[:MAX_TOOL_RESULT_CHARS],
                }
            )
    return {"answer": "Sorry, that took too many steps.", "tools_used": tools_used, "model": model}
