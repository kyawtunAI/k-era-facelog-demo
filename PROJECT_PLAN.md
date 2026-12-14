# K-Era FaceLog — Demo Web App · Project Plan

Goal, decisions, deployment, security, the step-by-step build, and progress. The system design (diagram, folder layout, data model, API, flows) is in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Goal

A **real, deployed web app** (public URL, HTTPS) that proves the core idea of K-Era FaceLog:

1. A person registers their face with a **live video liveness check** (look straight, blink, turn left, turn right).
2. They fill in a form: name, department, position, phone.
3. Face data and info are saved automatically to **Supabase**.
4. Later they scan their face (short liveness check). The system recognizes them and logs **check-in / check-out**.
5. The **attendance dashboard** shows them with photo, info, time and status.
6. Anyone can **remove their own face data** from the dashboard. It is wiped from the database and storage.

### In scope
| Feature | Notes |
|---|---|
| Liveness video (in the browser) | MediaPipe Face Landmarker: blink + head-turn detection |
| Face detection + matching (on the server) | OpenCV YuNet (detect) + SFace (128-number face vector) |
| Info form | Name, department, position, phone |
| Supabase | Postgres + pgvector for vectors, private Storage bucket for thumbnails |
| Attendance rules | First scan of the day = check-in (on time / late); later scans = check-out |
| Dashboard | Today's list, summary numbers, auto-refresh |
| Remove my data | Face-verified self-delete + admin "wipe all" |
| Deployment | Vercel (frontend + backend), GitHub, CI, preview + production |
| Public-demo safety | Consent, auto-delete after 7 days, rate limits, size limits |

### Out of scope (full version only)
QR codes, MiniFASNet anti-spoof, Google Sheet sync, sign-in and roles, admin approval, alerts, monthly report, AI assistant, Burmese UI.

---

## 2. Decisions

| Topic | Decision |
|---|---|
| Repo | One GitHub repo (monorepo) with `frontend/` and `backend/` |
| Frontend | Next.js (App Router, TypeScript, Tailwind, shadcn/ui) |
| Backend | FastAPI (Python 3.13), OpenCV 4.x (pinned `<5`: the 5.x graph engine is new and the SFace threshold was validated on 4.x) |
| Hosting | Vercel Hobby (free, non-commercial portfolio use): **2 Vercel projects** from the same repo (root dirs `frontend/` and `backend/`) |
| Same-origin API | Next.js rewrites `/api/*` to the backend URL, so the browser only ever talks to the frontend domain |
| Database | Supabase free tier, **2 projects**: `facelog-dev` (local + preview) and `facelog-prod` (production) |
| Who talks to Supabase | **Backend only**, with the service_role key. The browser never sees Supabase keys. |
| Face models | YuNet (~0.3 MB) + SFace (~37 MB) ONNX files **committed to the repo** in `backend/models/` (under GitHub's 100 MB file limit), loaded once per server instance |
| MediaPipe model | Self-hosted in `frontend/public/mediapipe/` (no dependency on an outside CDN) |
| Time zone | `Asia/Yangon` |
| Work start / grace | 09:00, 10 minutes grace (after 09:10 = late) |
| Scan cooldown | 60 s |
| Match threshold | SFace cosine similarity ≥ 0.363 (OpenCV's recommended value) |
| Data retention | All demo data auto-deleted **7 days** after registration |
| Cost | $0/month |

All tunable values live in environment variables (section 3).

---

## 3. Environment variables

| Name | Where | Example / notes |
|---|---|---|
| `SUPABASE_URL` | backend | from Supabase → Project Settings → API |
| `SUPABASE_SERVICE_ROLE_KEY` | backend | **secret**, never in frontend, never in chat |
| `ADMIN_KEY` | backend | long random string |
| `CRON_SECRET` | backend | long random string (Vercel sends it to the cron route) |
| `TOKEN_SECRET` | backend | signs delete tokens |
| `TIMEZONE` | backend | `Asia/Yangon` |
| `WORK_START` / `GRACE_MINUTES` | backend | `09:00` / `10` |
| `SCAN_COOLDOWN_SECONDS` | backend | `60` |
| `MATCH_THRESHOLD` | backend | `0.363` |
| `RETENTION_DAYS` | backend | `7` |
| `MAX_EMPLOYEES` | backend | `200` (stops abuse of the free tier) |
| `ALLOWED_ORIGINS` | backend | frontend URL(s) |
| `BACKEND_URL` | frontend | backend URL, used by the `/api/*` rewrite (server-side only) |

- **Local:** `backend/.env`, `frontend/.env.local` (both git-ignored; `.env.example` files committed).
- **Vercel:** set per environment (Development / Preview / Production). Preview uses the dev Supabase project; Production uses the prod project.

---

## 4. Deployment plan

| Item | Plan |
|---|---|
| Git | GitHub repo. `main` = production, feature branches → pull request → Vercel preview URL |
| CI | GitHub Actions: backend `ruff` + `pytest`, frontend `lint` + `typecheck` + `build` |
| Vercel project 1 | `k-era-facelog-api`, root `backend/`, FastAPI auto-detected, Python 3.13 |
| Vercel project 2 | `k-era-facelog`, root `frontend/`, Next.js |
| HTTPS | Automatic on Vercel. **Required:** browsers only allow the camera on HTTPS (or localhost) |
| Upload size | Vercel's request limit is 4.5 MB. 5 frames × ~60 KB is far under it; the backend also rejects anything over 1 MB per frame |
| Cold start | Models load once per instance; Vercel reuses warm instances. The first request after idle may take a few extra seconds (measured in step 3) |
| Rate limiting | Backend DB-based limits (e.g. 10 scans/min, 3 registrations/hour per IP), plus an optional Vercel Firewall rate-limit rule |
| Schedule | Daily cleanup job declared in `backend/vercel.json` |
| Domain | Free `*.vercel.app` subdomain (a custom domain can be added later) |
| Rollback | Vercel "Promote previous deployment" if a release breaks |

### Deployment risks to test early (step 3)
| Risk | Check |
|---|---|
| OpenCV + 37 MB model too big or slow on Vercel Python | Deploy `/api/health` that loads both models; measure size and cold start |
| `opencv-python-headless` install fails on Vercel | Same spike |
| Mobile camera + MediaPipe performance | Open the deployed liveness test page on a real phone |
| Supabase free project pauses when idle | Daily cleanup schedule keeps it active |

---

## 5. Privacy and safety (public demo)

- A consent checkbox before any camera use, linking to `/privacy`.
- Only a 128-number vector and one small thumbnail are stored. **No video is stored.** Frames are processed in memory and dropped.
- Self-delete any time (face-verified). All data is auto-deleted after 7 days.
- The dashboard is public and shows names and thumbnails of people registered in the last 7 days. The consent text says so clearly.
- Liveness is demo-grade: it stops a printed photo, but a good video replay can pass. The README and privacy page say so.
- No secrets in the repo, and the Supabase service key only on the server.

---

## 6. Build steps

Each step: I build it → I tell you how to check it → **you check** → you say "next".

### Step 1 · Repo + project setup
**Build:** git repo, folder layout, `.gitignore`, backend (venv, `requirements.txt`, `config.py`, `main.py` with `/api/health`), model files downloaded into `backend/models/`, frontend (Next.js + Tailwind + shadcn/ui) with home page and `/api/*` rewrite, `.env.example` files, GitHub Actions CI.
**You check:**
- `http://localhost:8000/api/health` → `{"ok": true, "models": true}`
- `http://localhost:3000` shows the home page; `http://localhost:3000/api/health` returns the same JSON through the rewrite
- Push to GitHub → CI goes green

**You do:** create an empty GitHub repo (or tell me to use your existing `K-Era-FaceLog` repo).

### Step 2 · Supabase projects + schema
**Build:** `supabase/schema.sql`: pgvector, `employees`, `attendance`, `rate_limits`, `match_face()`, RLS on, private bucket `faces`. Safe to run twice.
**You do:**
1. supabase.com → create `facelog-dev` and `facelog-prod` (free, Singapore region).
2. In each: SQL Editor → paste `schema.sql` → Run.
3. Put the dev project's URL + service_role key into `backend/.env` yourself (not in chat).

**You check:** Table Editor shows the 3 tables; Database → Functions shows `match_face`; Storage shows private `faces`.

### Step 3 · Deploy spike (catch deployment problems early)
**Build:** connect both folders to Vercel, set env vars, deploy. `/api/health` on Vercel loads both models and pings Supabase. Measure cold vs warm response time and function size.
**You do:** sign in to Vercel with GitHub and import the repo twice (I'll give exact settings), or authorize the Vercel tools here so I can do it.
**You check:** the live frontend URL opens; `https://<frontend>/api/health` → `{"ok":true,"models":true,"supabase":true}`. I'll write the timings into this file.

### Step 4 · Face service (YuNet + SFace)
**Build:** `face_service.py`: `detect`, `embed` (align + SFace + normalize), `similarity`, `process_frames` (rejects no face / multiple faces / identical frames / different people; returns the average vector + best thumbnail). Tests + `scripts/try_face.py` for your webcam.
**You check:** `try_face.py` shows high similarity between your own frames (~0.6–0.9); `pytest` passes.

### Step 5 · Data layer + attendance rules
**Build:** `db.py` (create, match, duplicate check, add attendance, today's view with signed URLs, delete one, wipe all, cleanup expired, rate-limit counter); `attendance.py` (check-in / check-out / late / cooldown in Asia/Yangon).
**You check:** `scripts/try_db.py` creates a fake person, matches it and deletes it. Watch it appear and disappear in Supabase. Tests pass (08:55 → on time, 09:11 → late, +30 s → cooldown, afternoon → check-out).

### Step 6 · API routes + security
**Build:** every route in [ARCHITECTURE.md §3](ARCHITECTURE.md#3-api-contract); size and count limits; rate limits; signed delete tokens; admin key; cron secret; CORS; friendly error reasons; route tests.
**You check:** `http://localhost:8000/docs`: register with 3 photos of yourself → scan another photo → check-in → identify → delete → everything gone in Supabase. Calling `/api/admin/wipe` without the key → 401.

### Step 7 · Liveness video component
**Build:** `LivenessCapture.tsx` (self-hosted MediaPipe, blink + yaw detection, step state machine, timer, oval guide, frame capture at 640 px). Debug page `/liveness-test` showing live blink score, yaw angle and captured frames.
**You check:** blink and head turns register live; the challenge completes and shows 3–5 frames; a photo on a phone screen can't pass the blink step. **Also open it on your phone** via a Vercel preview URL.

### Step 8 · Register page
**Build:** `/register`: consent → liveness → duplicate check → form (validation) → save → success screen.
**You check:** register yourself; a row and thumbnail appear in Supabase; a second try says "already registered as …".

### Step 9 · Scan page
**Build:** `/scan`, kiosk style: ready → liveness → result card (welcome / late / goodbye / already recorded / unknown) → auto-reset.
**You check:** all five result cases appear correctly, with times in Yangon time.

### Step 10 · Dashboard + remove my data
**Build:** `/dashboard`: summary cards (registered, present, late, not arrived, checked out), table with photo, info, check-in/out and status badge, 5 s auto-refresh. 🗑 Remove my data: face verify → "This is you: …" → confirm → deleted.
**You check:** you appear after scanning; Remove my data deletes your row, attendance and thumbnail in Supabase; scanning again → "Unknown face".

### Step 11 · Privacy, cleanup schedule, hardening
**Build:** `/privacy` page; daily cleanup schedule; `MAX_EMPLOYEES` cap; security headers; remove `/liveness-test`; check that no secrets are in git history.
**You check:** call the cleanup route with the secret → expired test rows removed; without the secret → 401; the privacy page reads clearly.

### Step 12 · Production launch + README
**Build:** production env vars on the prod Supabase project; deploy `main`; full test on the live URL with 2–3 people on laptop + phone; measure scan time (target: under 3 s warm); final README (what it is, screenshots/GIF, live link, how to run locally, how to deploy, how matching and liveness work, limits, privacy).
**You check:** the live URL works end to end from your phone, and the README is good enough for a stranger to run it.

---

## 7. Progress

Legend: ⬜ not started · 🔨 in progress · 👀 built, waiting for your check · ✅ checked by you

| # | Step | Status | Notes |
|---|---|---|---|
| 0 | Plan (this file) | ✅ | |
| 1 | Repo + project setup | 👀 | Built and verified locally. Not yet committed or pushed (CI runs on first push). Models: YuNet 0.2 MB, SFace 38.7 MB |
| 2 | Supabase projects + schema | ⬜ | You: create 2 Supabase projects |
| 3 | Deploy spike | ⬜ | You: Vercel import or authorize Vercel tools |
| 4 | Face service | ⬜ | |
| 5 | Data layer + attendance rules | ⬜ | |
| 6 | API routes + security | ⬜ | |
| 7 | Liveness video component | ⬜ | |
| 8 | Register page | ⬜ | |
| 9 | Scan page | ⬜ | |
| 10 | Dashboard + remove my data | ⬜ | |
| 11 | Privacy, cleanup, hardening | ⬜ | |
| 12 | Production launch + README | ⬜ | |

---

## 8. Open questions
1. **GitHub repo:** a new repo (e.g. `k-era-facelog-demo`), or inside your existing `K-Era-FaceLog` repo?
2. **Departments list** for the form dropdown. Default: Engineering, Sales, Marketing, HR, Finance, Operations, Other.
