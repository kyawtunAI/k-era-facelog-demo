# K-Era FaceLog — Demo Web App · Architecture

System design: views and permissions, components, folder layout, data model, API, flows and the AI assistant. The goal, decisions, deployment and build steps are in [PROJECT_PLAN.md](PROJECT_PLAN.md).

---

## 1. Two points of view

The demo has **one company** and two views.

| | **User view** (employees, public) | **Owner view** (sign-in required) |
|---|---|---|
| Who | Anyone visiting the site | The company owner, or a portfolio visitor via "Try owner view" |
| Register face + info | ✅ | – |
| Scan face (check in / out) | ✅ | – |
| See today's attendance list | ✅ read-only: name, department, check-in/out time, status | ✅ full: + photo, position, history, charts |
| Remove **own** face data | ✅ face-verified | – |
| Remove **any** employee | ❌ | ✅ owner only (not the demo viewer) |
| Edit anything | ❌ | ❌ (out of scope for the demo) |
| Ask the AI assistant | ❌ | ✅ |

### Owner roles
| Role | How they get in | Can do |
|---|---|---|
| `owner` | Email + password via Supabase Auth. The account is created by you; its email is listed in `OWNER_EMAILS`. | Dashboard, AI assistant, remove any employee, wipe all |
| `demo_viewer` | "Try owner view" button: no account, gets a signed 2-hour session | Dashboard, AI assistant (stricter rate limit). **No deletes.** |

---

## 2. System overview

```
                          https://k-era-facelog.vercel.app
┌─────────────────────────── Browser (Next.js on Vercel) ────────────────────────────┐
│  USER VIEW (public)                       OWNER VIEW (signed in)                   │
│  /             home: Register · Scan ·    /owner/login   email+password or         │
│                Attendance · Owner view                   "Try owner view"          │
│  /register     liveness video → form      /owner         dashboard: stats, charts, │
│  /scan         liveness video → result                   today list, history,      │
│  /attendance   today's list (read-only)                  remove employee           │
│                + 🗑 Remove my data         /owner/assistant  AI chat               │
│  /privacy                                                                          │
│                                                                                    │
│  <LivenessCapture>  MediaPipe Face Landmarker (runs on the device, ~30 fps)        │
│     blink: eyeBlink blendshapes · head turn: yaw angle · grabs 3–5 frames (640 px) │
└──────────────┬─────────────────────────────────────────────────────────────────────┘
               │ same-origin /api/*  (Next.js rewrite)
               ▼
┌──────────────────────────── FastAPI on Vercel (Python) ────────────────────────────┐
│  face_service.py   YuNet → 1 face/frame → align → SFace → 128-d vector             │
│  attendance.py     check-in only: on time / late / already checked in             │
│  auth.py           verifies Supabase JWT (owner) or signed demo session (viewer)   │
│  assistant/        tool-calling loop + 6 read-only tools  ──► Groq (OpenRouter     │
│                                                              as backup)            │
│  db.py             Supabase client (service_role key, server only)                 │
│  security.py       size limits, rate limits, cron secret                           │
│  /api/cron/cleanup daily: expire real users after 7 days, refresh sample data      │
└──────────────┬─────────────────────────────────────────────────────────────────────┘
               ▼
┌──────────────────────────────── Supabase ──────────────────────────────────────────┐
│  Auth: owner email+password accounts                                               │
│  Postgres + pgvector: employees, attendance, rate_limits, daily_attendance view,   │
│                       match_face()                                                 │
│  Storage: private bucket "faces" (one thumbnail per person, signed URLs, owner only)│
└────────────────────────────────────────────────────────────────────────────────────┘
```

### Folder layout
```
k-era-facelog-demo/
├── PROJECT_PLAN.md            # goal, decisions, deployment, steps, progress
├── ARCHITECTURE.md            # this file
├── .github/workflows/ci.yml   # lint + tests on every push / PR
├── supabase/
│   ├── schema.sql             # run once per Supabase project
│   └── seed_sample.sql        # "Golden Lotus Trading" sample employees (optional)
├── backend/                   # Vercel project #1 (root dir = backend)
│   ├── main.py                # FastAPI app (Vercel entrypoint)
│   ├── face_service.py
│   ├── attendance.py
│   ├── auth.py
│   ├── db.py
│   ├── security.py
│   ├── config.py
│   ├── assistant/
│   │   ├── agent.py           # tool-calling loop, provider fallback
│   │   ├── tools.py           # 6 read-only tools
│   │   └── prompts.py
│   ├── models/                # yunet + sface .onnx (committed)
│   ├── scripts/               # download_models, try_face, try_db, seed_sample, eval_assistant
│   ├── tests/
│   ├── requirements.txt
│   ├── vercel.json            # function config, daily schedule
│   └── .env.example
└── frontend/                  # Vercel project #2 (root dir = frontend)
    ├── app/
    │   ├── page.tsx                  # home
    │   ├── register/ scan/ attendance/ privacy/        # user view
    │   └── owner/{login,page,assistant}/                # owner view
    ├── components/LivenessCapture.tsx
    ├── lib/{api.ts,supabase.ts}
    ├── public/mediapipe/      # wasm + face_landmarker.task
    ├── next.config.ts         # /api/* rewrite → BACKEND_URL
    └── .env.example
```

---

## 3. Data model (Supabase)

### `employees`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | `gen_random_uuid()` |
| full_name | text | required, max 80 chars |
| department | text | required |
| position | text | |
| phone | text | owner view only; never sent to the AI |
| face_embedding | vector(128) | L2-normalized SFace vector. **Null for sample employees.** |
| photo_path | text | `faces/{id}.jpg` |
| is_sample | boolean | `true` for "Golden Lotus Trading" sample people (no face, never matched) |
| consent_at | timestamptz | when they ticked the consent box |
| created_at | timestamptz | `now()` |
| expires_at | timestamptz | `created_at + 7 days` for real users; null for samples |

### `attendance`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| employee_id | uuid FK → employees.id | **ON DELETE CASCADE** |
| event_type | text | always `check_in` (check-in only) |
| status | text | `on_time` / `late` (check-in only) |
| similarity | real | match score (null for samples) |
| created_at | timestamptz | `now()` |

### `rate_limits`
| Column | Type | Notes |
|---|---|---|
| key | text | e.g. `scan:{ip-hash}`, `assistant:{session}` |
| window_start | timestamptz | |
| count | int | |

### View `daily_attendance`
One row per employee per day (Asia/Bangkok date): `day, employee_id, full_name, department, position, check_in, status, is_sample`. Used by both dashboards and every AI tool, so the AI never sees raw tables.

### Function `match_face(query vector(128), min_similarity float)`
Returns the closest **non-sample** employee (`id, full_name, department, position, similarity`), where `similarity = 1 - (face_embedding <=> query)`, only if it is ≥ `min_similarity`.

### Security
- Row Level Security **on** for all tables, with **no policies**. The browser's publishable key can read nothing; it is used only for owner sign-in.
- All data goes through the backend, which uses the service_role key (Vercel env vars and local `.env` only).
- Bucket `faces` is private. Only owner-view endpoints return 1-hour signed photo URLs.

---

## 4. API contract

Every error is `{"detail": {"reason", "message", ...}}`: `reason` is a stable code for the UI, `message` is friendly English. Limits per network (salted IP hash, never the raw IP): faces/check 30/h, register 5/h, scan and identify 10/min, demo sessions 10/h. Frames: max 1 MB each. Sample employees can't be deleted.

### Public (user view)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/health` | – | `{ok, models, supabase, version}` |
| GET | `/api/config` | – | `{departments, timezone, work_start, grace_minutes, retention_days}` |
| POST | `/api/faces/check` | multipart `frames[]` (3–5) | `{ok:true}`, or error 422 `{reason}` / 409 `duplicate_face` + `duplicate_of` |
| POST | `/api/register` | multipart `frames[]` + `full_name, department, position, phone, consent=true` | `{employee}` (public fields) |
| POST | `/api/scan` | multipart `frames[]` (2–3) | `{matched:true, already_checked_in:false, employee, status, time}` / `{matched:true, already_checked_in:true, employee, status, time}` (earlier check-in) / `{matched:false, reason}` |
| GET | `/api/attendance/today` | – | rows: `full_name, department, check_in, status, is_sample` (no photos, no phone) |
| POST | `/api/me/identify` | multipart `frames[]` (2–3) | `{employee, delete_token}` (signed, 2 min) |
| DELETE | `/api/me` | `{delete_token}` | `{deleted:true}`: row, vector, attendance, thumbnail |

### Owner view (header `Authorization: Bearer <token>`)
| Method | Path | Role | Returns |
|---|---|---|---|
| POST | `/api/owner/demo-session` | none (public button) | `{token, role:"demo_viewer", expires_at}` |
| GET | `/api/owner/me` | owner, demo_viewer | `{email?, role}` |
| GET | `/api/owner/dashboard?date=` | owner, demo_viewer | summary numbers, today's list with photos, last-7-days chart data, department table |
| GET | `/api/owner/employees/{id}/history` | owner, demo_viewer | that person's last 7 days |
| POST | `/api/owner/assistant` | owner, demo_viewer | body `{messages}` → `{answer, tools_used[]}` |
| DELETE | `/api/owner/employees/{id}` | **owner only** | `{deleted:true}` |
| DELETE | `/api/owner/wipe` | **owner only** | `{deleted_count}` (real users only; samples stay) |

### System
| Method | Path | Auth | Returns |
|---|---|---|---|
| GET | `/api/cron/cleanup` | `Authorization: Bearer CRON_SECRET` | `{expired, samples_refreshed}` |

**Error reasons** (each shown as a friendly message): `no_face`, `multiple_faces`, `frames_identical`, `frames_different_people`, `duplicate_face`, `unknown_face`, `too_many_requests`, `payload_too_large`, `not_signed_in`, `forbidden`, `assistant_busy`.

---

## 5. Flows

### User: register
```
/register → consent checkbox → camera permission → <LivenessCapture mode="register">
  look straight → blink → turn left → turn right  (20 s limit)
  → POST /api/faces/check   ✗ show reason + Try again   ✓ show form
  → submit → POST /api/register
       server: vectors → average → normalize → insert row → upload thumbnail
  → "Registered ✓ (auto-deleted in 7 days)" → Go to Scan
```

### User: scan
```
/scan → <LivenessCapture mode="scan">  one random step (blink OR turn) + look straight (8 s)
  → POST /api/scan → match_face()
       no match                  → "Unknown face, please register"
       first scan today          → check_in (on_time if ≤ 09:10 Thailand time, else late)
       already checked in today  → "Already checked in at 08:52" (nothing recorded)
  → result card for 5 s → "See today's attendance" link
```

### User: attendance list + remove my data
```
/attendance → read-only table (name, department, in, out, status), auto-refresh 10 s
  sample people shown with a "Sample" tag
🗑 Remove my data → <LivenessCapture mode="scan"> → POST /api/me/identify
  → "This is you: Ko Aung, Engineering. Delete everything?" → DELETE /api/me
  → "Your face data has been removed"
```

### Owner: sign in
```
/owner/login
  ├─ email + password (Supabase Auth) → backend checks email ∈ OWNER_EMAILS → role owner
  └─ "Try owner view" → POST /api/owner/demo-session → role demo_viewer (2 h)
→ /owner
```

### Owner: dashboard
```
/owner → cards: Registered · Present · Late · Not arrived · Checked out
       → today's table with photos (click a row → 7-day history)
       → 7-day chart (on time vs late per day) · department table
       → owner only: 🗑 remove employee, "Wipe all real users"
       → auto-refresh 10 s
```

### Owner: AI assistant
```
/owner/assistant → suggested question chips + chat box
  → POST /api/owner/assistant → answer + "🔧 Tools used" (expandable)
```

### Daily cleanup
A Vercel scheduled job calls `/api/cron/cleanup` once a day:
- deletes real users past `expires_at` (attendance cascades, thumbnails removed)
- refreshes sample attendance so the last 7 days always have data
- deletes old `rate_limits` rows
- the daily query also stops the free Supabase project from pausing when idle

---

## 6. AI assistant

### Design: fixed read-only tools, not AI-written SQL
```
Owner question ─► /api/owner/assistant ─► LLM chooses tool(s) ─► Python tools read daily_attendance
                                                                  (counts and times computed in code)
                         answer written ONLY from tool results ◄──┘
```
- **Accurate:** numbers come from code; the model only phrases them.
- **Safe:** tools are read-only; the model cannot change or delete anything.
- **Private:** tools never return face vectors, photos or phone numbers.

### Tools
| Tool | Arguments | Returns |
|---|---|---|
| `get_day_summary` | `date` | registered, present, on time, late, not arrived (today) / absent (past work day) |
| `list_people` | `status` (present / on_time / late / not_arrived / all), `date`, `department` | names, departments, check-in times |
| `find_employee` | `name` | best matches (handles misspelling and Burmese/English name variants) |
| `get_person_attendance` | `name`, `from`, `to` | day-by-day check-in and status, totals |
| `get_department_stats` | `department?`, `from`, `to` | attendance and late rate per department |
| `get_late_ranking` | `from`, `to`, `limit` | most-late people |

Data range is the last 7 days (that is all the demo keeps).

### Model and loop
| Item | Choice |
|---|---|
| Provider | Groq free tier, `openai/gpt-oss-120b` (OpenAI-compatible API) |
| Backup | `ASSISTANT_FALLBACK_MODEL`, used if the main model errors or is rate-limited: on OpenRouter when `OPENROUTER_API_KEY` is set, otherwise Groq `openai/gpt-oss-20b` |
| Loop | Plain tool-calling loop in Python (max 4 tool rounds), no LangGraph (keeps the Vercel function small) |
| Temperature | 0 |
| System prompt | Today's date and time in Asia/Bangkok; company rules (09:00 start, 10 min grace); "answer only from tool results; if there's no data, say so"; reply in the user's language (English or Burmese); keep answers short |
| Limits | 5 questions/min per session, 20/day per demo viewer, 300/day total; max 6 turns of history |

### Evaluation
`scripts/eval_assistant.py` runs 10 fixed questions (7 English, 3 Burmese) against the sample data and checks the answers against expected facts. Target: 10/10. Score goes in the README.

---

## 7. Liveness details

Register: straight 📸 → blink → left 📸 / right 📸 (random order) → straight 📸 = 4 frames. Scan: straight 📸 → blink → straight 📸 = 2 frames. Frames are 640 px JPEGs; no video is recorded. MediaPipe runs in the browser from this site's own files (`/mediapipe`, `/models/face_landmarker.task`), GPU with CPU fallback.

| Check | How | Pass rule |
|---|---|---|
| One face | Face Landmarker `numFaces: 2` | exactly 1 face detected |
| Blink | blendshapes `eyeBlinkLeft`, `eyeBlinkRight` | both > 0.5, then both < 0.2 |
| Turn left / right | yaw = nose offset from the eye midpoint, in eye distances (same measure as the backend) | beyond ±0.25, held 0.15 s; order is random |
| Look straight | \|yaw\| < 0.12 | held for 0.5 s |
| Distance | outer-eye distance 8–45 % of frame width | else "move closer / back" |
| Time limit | whole challenge | 30 s, then "Try again" |
| Server: not a still image | mean pixel difference between frames | above a small minimum |
| Server: same person | SFace similarity between frames | all pairs ≥ 0.5 |
