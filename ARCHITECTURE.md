# K-Era FaceLog — Demo Web App · Architecture

System design: components, folder layout, data model, API and flows. The goal, decisions, deployment and build steps are in [PROJECT_PLAN.md](PROJECT_PLAN.md).

---

## 1. System overview

```
                         https://k-era-facelog.vercel.app
┌──────────────────────────── Browser (Next.js on Vercel) ───────────────────────────┐
│  /            home + privacy notice                                                │
│  /register    liveness video → info form → done                                    │
│  /scan        liveness video (short) → welcome / unknown                           │
│  /dashboard   today's attendance · 🗑 Remove my data (face-verified)                │
│  /privacy     what is stored, for how long, how to delete                          │
│                                                                                    │
│  <LivenessCapture>  MediaPipe Face Landmarker (runs on the device, ~30 fps)        │
│     blink: eyeBlink blendshapes · head turn: yaw angle · grabs 3–5 frames          │
│     frames resized to 640 px JPEG (~60 KB each) before upload                      │
└──────────────┬─────────────────────────────────────────────────────────────────────┘
               │ same-origin /api/*  (Next.js rewrite)
               ▼
┌──────────────────────────── FastAPI on Vercel (Python) ────────────────────────────┐
│  face_service.py   YuNet → 1 face/frame → align → SFace → 128-d vector             │
│                    frame checks: not a still image, same person in all frames      │
│  attendance.py     check-in / check-out / late / cooldown                          │
│  db.py             Supabase client (service_role key, server only)                 │
│  security.py       size limits, rate limits, admin key, cron secret                │
│  /api/cron/cleanup daily: delete data older than 7 days (also keeps Supabase awake)│
└──────────────┬─────────────────────────────────────────────────────────────────────┘
               ▼
┌──────────────────────────────── Supabase ──────────────────────────────────────────┐
│  Postgres + pgvector: employees, attendance, rate_limits, match_face()             │
│  Storage: private bucket "faces" (one thumbnail per person, signed URLs only)      │
└────────────────────────────────────────────────────────────────────────────────────┘
```

### Folder layout
```
k-era-facelog-demo/
├── PROJECT_PLAN.md            # goal, decisions, deployment, steps, progress
├── ARCHITECTURE.md            # this file
├── README.md                  # written in the final step
├── .github/workflows/ci.yml   # lint + tests on every push / PR
├── supabase/
│   └── schema.sql             # run once per Supabase project
├── backend/                   # Vercel project #1 (root dir = backend)
│   ├── main.py                # FastAPI app (Vercel entrypoint)
│   ├── face_service.py
│   ├── attendance.py
│   ├── db.py
│   ├── security.py
│   ├── config.py
│   ├── models/                # yunet + sface .onnx (committed)
│   ├── tests/
│   ├── requirements.txt
│   ├── vercel.json            # function memory/duration, daily schedule
│   └── .env.example
└── frontend/                  # Vercel project #2 (root dir = frontend)
    ├── app/{page,register,scan,dashboard,privacy}/
    ├── components/LivenessCapture.tsx
    ├── lib/api.ts
    ├── public/mediapipe/      # wasm + face_landmarker.task
    ├── next.config.ts         # /api/* rewrite → BACKEND_URL
    └── .env.example
```

---

## 2. Data model (Supabase)

### `employees`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | `gen_random_uuid()` |
| full_name | text | required, max 80 chars |
| department | text | required |
| position | text | |
| phone | text | |
| face_embedding | vector(128) | L2-normalized SFace vector (average of frames) |
| photo_path | text | `faces/{id}.jpg` |
| consent_at | timestamptz | when they ticked the consent box |
| created_at | timestamptz | `now()` |
| expires_at | timestamptz | `created_at + 7 days` (cleanup deletes after this) |

### `attendance`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| employee_id | uuid FK → employees.id | **ON DELETE CASCADE** |
| event_type | text | `check_in` / `check_out` |
| status | text | `on_time` / `late` (check-in only) |
| similarity | real | match score |
| created_at | timestamptz | `now()` |

### `rate_limits`
| Column | Type | Notes |
|---|---|---|
| key | text | e.g. `scan:{ip-hash}` |
| window_start | timestamptz | |
| count | int | |

(A database-backed limit is needed because serverless instances don't share memory. IPs are stored hashed.)

### Function `match_face(query vector(128), min_similarity float)`
Returns the single closest employee (`id, full_name, department, position, similarity`), where `similarity = 1 - (face_embedding <=> query)`, only if it is ≥ `min_similarity`.

### Security rules
- Row Level Security **on** for all tables, with **no policies**. The public anon key can read nothing.
- The backend uses the service_role key, stored only in Vercel env vars and local `.env`.
- Bucket `faces` is private. The dashboard gets 1-hour signed URLs from the backend.

---

## 3. API contract

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/health` | – | `{ok, models, supabase, version}` |
| POST | `/api/faces/check` | multipart `frames[]` (3–5) | `{ok}` or `{ok:false, reason, duplicate_of?}` |
| POST | `/api/register` | multipart `frames[]` + `full_name, department, position, phone, consent=true` | `{employee}` |
| POST | `/api/scan` | multipart `frames[]` (2–3) | `{matched:true, employee, event_type, status, time, similarity}` / `{matched:true, cooldown:true, last_time}` / `{matched:false, reason}` |
| GET | `/api/attendance/today` | – | one row per person: info, signed photo URL, check-in, last check-out, status |
| POST | `/api/me/identify` | multipart `frames[]` (2–3) | `{employee, delete_token}`. The token is short-lived (2 min) and signed. |
| DELETE | `/api/me` | `{delete_token}` | `{deleted:true}`: row, vector, attendance, thumbnail |
| DELETE | `/api/admin/wipe` | header `X-Admin-Key` | `{deleted_count}` |
| GET | `/api/cron/cleanup` | header `Authorization: Bearer CRON_SECRET` | `{deleted_count}` |

**Error reasons** (each shown as a friendly message in the UI): `no_face`, `multiple_faces`, `frames_identical`, `frames_different_people`, `duplicate_face`, `unknown_face`, `too_many_requests`, `payload_too_large`.

---

## 4. Flows

### Register
```
/register → consent checkbox → camera permission → <LivenessCapture mode="register">
  look straight → blink → turn left → turn right  (20 s limit)
  → POST /api/faces/check  ✗ show reason + Try again   ✓ show form
  → submit → POST /api/register
       server: vectors → average → normalize → insert row → upload thumbnail
  → "Registered ✓  (your data is auto-deleted in 7 days)" → Go to Scan
```

### Scan
```
/scan → <LivenessCapture mode="scan">  one random step (blink OR turn) + look straight (8 s)
  → POST /api/scan → match_face()
       no match                  → "Unknown face, please register"
       < 60 s since last event   → "Already recorded at 8:52 AM"
       first event today         → check_in (on_time if ≤ 09:10, else late)
       otherwise                 → check_out
  → result card for 5 s → back to ready
```

### Remove my data (face-verified, so nobody can delete someone else)
```
/dashboard → 🗑 Remove my data → <LivenessCapture mode="scan">
  → POST /api/me/identify → "This is you: Ko Aung, Engineering. Delete everything?"
  → confirm → DELETE /api/me {delete_token}
       server: delete thumbnail → delete row (attendance cascades)
  → "Your face data has been removed" → you disappear from the dashboard
```

### Admin wipe
Hidden admin action (or a curl command) with `X-Admin-Key`. Clears everything after a demo session.

### Daily cleanup
A Vercel scheduled job calls `/api/cron/cleanup` once a day. It deletes people past `expires_at` and old rate-limit rows. The daily database query also stops the free Supabase project from pausing after 7 days without activity.
