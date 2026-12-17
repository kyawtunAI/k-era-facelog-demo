# K-Era FaceLog — Demo Web App · Project Plan

Goal, decisions, deployment, security, the step-by-step build, and progress. The system design (views, diagram, folder layout, data model, API, flows, AI assistant) is in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Goal

A **real, deployed web app** (public URL, HTTPS) for one demo company, with two points of view.

### User view (employees, public)
1. **Register:** face with a live video liveness check (look straight, blink, turn left, turn right), then a form (name, department, position, phone). Saved automatically to **Supabase**.
2. **Scan:** a short liveness check. The system recognizes them and logs a **check-in** (one per day; no check-out).
3. **Attendance list:** read-only. They can see that they are on today's list. They can't edit anything or use the AI.
4. **Remove my data:** face-verified, wipes their face data from the database and storage.

### Owner view (sign-in required)
1. **Dashboard:** who is in, late or not arrived, with photos, 7-day history and charts.
2. **AI assistant:** ask about attendance in English or Burmese ("Who was late this week?"). Answers come only from real data.
3. **Remove an employee** (real owner only).

Portfolio visitors can press **"Try owner view"** to see the dashboard and AI without an account (no deletes).

### In scope
| Feature | Notes |
|---|---|
| Liveness video (in the browser) | MediaPipe Face Landmarker: blink + head-turn detection |
| Face detection + matching (on the server) | OpenCV YuNet (detect) + SFace (128-number face vector) |
| Supabase | Auth (owner sign-in), Postgres + pgvector, private Storage bucket for thumbnails |
| Attendance rules | Check-in only: first scan of the day = check-in (on time / late); later scans that day record nothing ("already checked in at …"). No check-out |
| User attendance list | Read-only, no photos, no phone numbers |
| Owner dashboard | Stats, today's list with photos, 7-day chart, department table, per-person history |
| AI assistant (owner only) | Groq tool-calling with 6 read-only tools, English + Burmese |
| Sample data | "Golden Lotus Trading" sample employees with a rolling 7-day history, so the dashboard and AI have data |
| Remove data | User: face-verified self-delete. Owner: remove any employee, wipe all real users |
| Deployment | Vercel (frontend + backend), GitHub, CI, preview + production |
| Public-demo safety | Consent, auto-delete after 7 days, rate limits, size limits |

### Out of scope (full version only)
Google Sheet sync, QR codes, MiniFASNet anti-spoof, multiple companies, admin role and approvals, editing records, company settings UI, alerts, monthly report, Burmese UI (the AI answers in Burmese, but the UI is English).

---

## 2. Decisions

| Topic | Decision |
|---|---|
| Repo | `github.com/kyawtunAI/k-era-facelog-demo` (private for now), monorepo with `frontend/` and `backend/` |
| Frontend | Next.js 16 (App Router, TypeScript, Tailwind, shadcn/ui) |
| Backend | FastAPI (Python 3.13), OpenCV 4.x (pinned `<5`: the 5.x graph engine is new and the SFace threshold was validated on 4.x) |
| Hosting | Vercel Hobby (free, non-commercial portfolio use): **2 Vercel projects** from the same repo (root dirs `frontend/` and `backend/`) |
| Same-origin API | Next.js rewrites `/api/*` to the backend URL, so the browser only ever talks to the frontend domain |
| Database | Supabase free tier, **1 project** (`facelog-dev-demo`) shared by local, preview and production. The free plan allows 2 projects per account and one is already used elsewhere. Acceptable for a one-developer demo: test data is wiped before launch, and schema changes are tested on a local Postgres first. To split later: create a second project, run `schema.sql`, change two Vercel env vars. |
| Data access | **All data goes through the backend** with the service_role key. The browser only gets Supabase's public publishable key, used for owner sign-in. |
| Owner sign-in | Supabase Auth email + password. You create the owner account; its email goes in `OWNER_EMAILS`. No public sign-up. |
| Try owner view | Backend issues a signed 2-hour `demo_viewer` session: dashboard + AI, no deletes |
| AI model | Groq free tier `openai/gpt-oss-120b`; `gpt-oss-20b` as backup (or an OpenRouter model if keyed); plain tool-calling loop (no LangGraph) |
| AI languages | Answers in the language of the question (English or Burmese) |
| Face models | YuNet (0.2 MB) + SFace (38.7 MB) ONNX files committed in `backend/models/` |
| MediaPipe model | Self-hosted in `frontend/public/mediapipe/` |
| Company | One fixed demo company. Departments: Engineering, Sales, Marketing, HR, Finance, Operations, Other |
| Time zone | `Asia/Bangkok` (Thailand time, UTC+7) |
| Work start / grace | 09:00, 10 minutes grace (after 09:10 = late) |
| Match threshold | SFace cosine similarity ≥ 0.363 (OpenCV's recommended value) |
| Data retention | Real users auto-deleted **7 days** after registration; sample data refreshed daily |
| Cost | $0/month |

All tunable values live in environment variables (section 3).

---

## 3. Environment variables

| Name | Where | Example / notes |
|---|---|---|
| `SUPABASE_URL` | backend | Supabase → Project Settings → API |
| `SUPABASE_SERVICE_ROLE_KEY` | backend | **secret**, never in frontend, never in chat |
| `OWNER_EMAILS` | backend | comma-separated owner emails |
| `TOKEN_SECRET` | backend | signs demo-viewer sessions and delete tokens |
| `CRON_SECRET` | backend | Vercel sends it to the cron route |
| `GROQ_API_KEY` | backend | **secret**, from console.groq.com |
| `OPENROUTER_API_KEY` | backend | optional backup, **secret** |
| `ASSISTANT_MODEL` | backend | `openai/gpt-oss-120b` |
| `ASSISTANT_FALLBACK_MODEL` | backend | `openai/gpt-oss-20b` (on Groq; an OpenRouter model id if `OPENROUTER_API_KEY` is set) |
| `TIMEZONE` | backend | `Asia/Bangkok` (frontend: `lib/time.ts`; database view: `schema.sql`) |
| `WORK_START` / `GRACE_MINUTES` | backend | `09:00` / `10` |
| `MATCH_THRESHOLD` | backend | `0.363` |
| `RETENTION_DAYS` | backend | `7` |
| `MAX_EMPLOYEES` | backend | `200` |
| `ALLOWED_ORIGINS` | backend | frontend URL(s) |
| `BACKEND_URL` | frontend | backend URL for the `/api/*` rewrite (server-side only) |
| `NEXT_PUBLIC_SUPABASE_URL` | frontend | same project URL (public) |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | frontend | public key, owner sign-in only (RLS blocks all table access) |

- **Local:** `backend/.env`, `frontend/.env.local` (git-ignored; `.env.example` files committed).
- **Vercel:** Preview and Production use the same Supabase project (see Decisions).

---

## 4. Deployment plan

| Item | Plan |
|---|---|
| Git | `main` = production; feature branches → pull request → Vercel preview URL. Commits in this repo must be authored by `kyawtunAI` (Vercel Hobby only deploys the owner's commits); set in the repo's local git config |
| CI | GitHub Actions: backend `ruff` + `pytest`, frontend `lint` + `build` + `typecheck` (✅ running) |
| Vercel project 1 | `k-era-facelog-api` (team K-Era), root `backend/`, FastAPI auto-detected, Python 3.13, functions in `sin1` (Singapore, next to Supabase). URL: https://api.facelogaidemo.k-era.dev (custom domain; also https://k-era-facelog-api-five.vercel.app) |
| Vercel project 2 | `k-era-facelog` (team K-Era), root `frontend/`, Next.js. URL: https://facelogaidemo.k-era.dev (custom domain, DNS on Cloudflare; also https://k-era-facelog.vercel.app) |
| HTTPS | Automatic on Vercel. **Required:** browsers only allow the camera on HTTPS (or localhost) |
| Upload size | Vercel's request limit is 4.5 MB. 5 frames × ~60 KB is far under it; the backend rejects anything over 1 MB per frame |
| Cold start | Models load once per instance; Vercel reuses warm instances. First request after idle may be slower (measured in step 3) |
| Rate limiting | DB-based: 10 scans/min and 3 registrations/hour per IP; AI 5/min per session, 20/day per demo viewer, 300/day total |
| Schedule | Daily cleanup job in `backend/vercel.json` |
| Domain | Free `*.vercel.app` subdomain |
| Rollback | Vercel "Promote previous deployment" |

### Deployment risks to test early (step 3)
| Risk | Check |
|---|---|
| OpenCV + 38.7 MB model too big or slow on Vercel Python | Deploy `/api/health` that loads both models; measure size and cold start |
| `opencv-python-headless` install fails on Vercel | Same test |
| Mobile camera + MediaPipe performance | Open the deployed liveness test page on a real phone (step 8) |
| Supabase free project pauses when idle | Daily cleanup schedule keeps it active |
| Groq free rate limit | Friendly "assistant busy, try again in a minute" + OpenRouter backup |

---

## 5. Privacy and safety (public demo)

- A consent checkbox before any camera use, linking to `/privacy`.
- Only a 128-number vector and one small thumbnail are stored. **No video is stored.** Frames are processed in memory and dropped.
- The **public** attendance list shows only name, department, times and status (no photos, no phone numbers). Photos are only in the owner view.
- Self-delete any time (face-verified). Real users are auto-deleted after 7 days.
- The AI only sees names, departments, positions and times, never faces, photos or phone numbers.
- Demo viewers can't delete anything.
- Liveness is demo-grade: it stops a printed photo, but a good video replay can pass. The README and privacy page say so.
- No secrets in the repo. The Supabase service key and Groq key are only on the server.

---

## 6. Build steps

Each step: I build it → I tell you how to check it → **you check** → you say "next".

### Step 1 · Repo + project setup ✅
Backend (`/api/health` loads both models), models committed, Next.js frontend with `/api/*` rewrite, CI. Pushed and CI green.

### Step 2 · Supabase project + schema
**Build:** `supabase/schema.sql`: pgvector, `employees` (with `is_sample`), `attendance`, `rate_limits`, `daily_attendance` view, `match_face()` (skips samples), RLS on, private bucket `faces`. Safe to run twice.
**You do:**
1. supabase.com → create one project (free, Singapore region).
2. SQL Editor → paste `schema.sql` → Run.
3. Put the project URL + secret key into `backend/.env` yourself (not in chat).

**You check:** Table Editor shows the 3 tables; the `daily_attendance` view and `match_face` function exist; Storage shows private `faces`.

### Step 3 · Deploy test on Vercel
**Build:** connect both folders to Vercel, set env vars, deploy. `/api/health` on Vercel loads both models and pings Supabase. Measure cold vs warm time and function size.
**You do:** sign in to Vercel with GitHub and import the repo twice (I'll give exact settings), or authorize the Vercel tools here.
**You check:** `https://<frontend>/api/health` → `{"ok":true,"models":true,"supabase":true}`. Timings recorded here.

### Step 4 · Face service (YuNet + SFace)
**Build:** `face_service.py`: `detect`, `embed`, `similarity`, `process_frames` (rejects no face / multiple faces / identical frames / different people; returns average vector + best thumbnail). Tests + `scripts/try_face.py`.
**You check:** `try_face.py` on your webcam shows high similarity between your own frames (~0.6–0.9); `pytest` passes.

### Step 5 · Data layer, attendance rules, sample data
**Build:** `db.py` (create, match, duplicate check, attendance, daily view, delete one, wipe real users, cleanup, rate-limit counter); `attendance.py` (check-in only, on time / late, in Asia/Bangkok); `scripts/seed_sample.py` (12 "Golden Lotus Trading" sample employees, 7 days of realistic attendance).
**You check:** `try_db.py` creates, matches and deletes a fake person in Supabase. The seed shows 12 sample people with history. Tests pass (08:55 → on time, 09:11 → late, any later scan that day → already checked in).

### Step 6 · Owner sign-in + roles
**Build:** `auth.py`: verify the Supabase JWT, check `OWNER_EMAILS` → `owner`; signed `demo_viewer` sessions; FastAPI dependencies `require_owner_view` and `require_owner`. Frontend Supabase client for sign-in.
**You do:** in Supabase → Authentication: turn off public sign-ups and create your owner user (email + password).
**You check:** sign in at `/owner/login` → reaches a placeholder `/owner`; wrong password → error; "Try owner view" → works; calling an owner-only route as demo viewer → 403.

### Step 7 · API routes + security
**Build:** every route in [ARCHITECTURE.md §4](ARCHITECTURE.md#4-api-contract) except the assistant; size and count limits; rate limits; signed delete tokens; cron secret; CORS; friendly error reasons; route tests.
**You check:** at `http://localhost:8000/docs`: register with 3 photos → scan → check-in → `/api/attendance/today` shows you without photo or phone → identify → delete → everything gone in Supabase.

### Step 8 · Liveness video component
**Build:** `LivenessCapture.tsx` (self-hosted MediaPipe, blink + yaw detection, step state machine, timer, oval guide, frame capture at 640 px). **Camera picker** when there is more than one camera (laptops often list a virtual camera such as NVIDIA Broadcast or an infrared Windows Hello camera first); remember the choice. Debug page `/liveness-test`.
**You check:** blink and head turns register live; the challenge completes and shows 3–5 frames; a photo on a phone screen can't pass the blink step. Also try it on your phone through a Vercel preview URL.

### Step 9 · User view: Register page
**Build:** `/register`: consent → liveness → duplicate check → form → save → success screen.
**You check:** register yourself; row + thumbnail appear in Supabase; a second try says "already registered as …".

### Step 10 · User view: Scan page
**Build:** `/scan`: ready → liveness → result card (on time / late / already checked in / unknown) → auto-reset, with a link to the attendance list.
**You check:** all four result cases appear correctly, with Thailand times.

### Step 11 · User view: Attendance list + Remove my data
**Build:** `/attendance`: read-only table (name, department, in, out, status; "Sample" tag), auto-refresh. 🗑 Remove my data: face verify → "This is you: …" → confirm → deleted. Home page links updated.
**You check:** you appear on the list after scanning; there are no edit controls or AI; Remove my data deletes your row, attendance and thumbnail in Supabase; scanning again → "Unknown face".

### Step 12 · Owner view: Dashboard
**Build:** `/owner`: summary cards, today's table with photos, per-person 7-day history, 7-day on-time/late chart, department table, auto-refresh. Owner only: remove employee, wipe real users. Demo viewer: those buttons hidden (and blocked by the API).
**You check:** as owner, you see yourself with photo and history and can remove an employee; as demo viewer, no delete buttons and a direct API call returns 403.

### Step 13 · Owner view: AI assistant
**Build:** `assistant/` (6 read-only tools, Groq loop, OpenRouter backup, system prompt, limits); `/owner/assistant` chat page with suggested-question chips and a "🔧 Tools used" box; `scripts/eval_assistant.py` (10 questions: 7 English, 3 Burmese).
**You do:** get a free Groq API key (console.groq.com) and put it in `backend/.env` yourself.
**You check:** ask "Who was late today?", "How many times was Ko Aung late this week?" and a Burmese question; answers match the dashboard; the eval prints its score (target 10/10); the user view has no AI anywhere.

### Step 14 · Privacy, cleanup schedule, hardening
**Build:** `/privacy` page; daily cleanup schedule (expire real users, refresh sample data); `MAX_EMPLOYEES` cap; security headers; remove `/liveness-test`; check for secrets in git history.
**You check:** the cleanup route with the secret removes expired test rows and refreshes samples; without the secret → 401; the privacy page reads clearly.

### Step 15 · Production launch + README
**Build:** wipe test users from Supabase; check production env vars; deploy `main`; full test on the live URL with 2–3 people on laptop + phone; measure scan time (target: under 3 s warm); final README (live link, screenshots/GIF, two views, how matching, liveness and the AI work, AI eval score, limits, privacy, how to run and deploy).
**You check:** the live URL works end to end from your phone in both views, and the README is good enough for a stranger to run it.

---

## 7. Progress

Legend: ⬜ not started · 🔨 in progress · 👀 built, waiting for your check · ✅ done

| # | Step | Status | Notes |
|---|---|---|---|
| 0 | Plan | ✅ | Revised: owner + user views, AI assistant, no Google Sheet |
| 1 | Repo + project setup | ✅ | github.com/kyawtunAI/k-era-facelog-demo (private), CI green |
| 2 | Supabase project + schema | ✅ | One project (`facelog-dev-demo`) for all environments; checker: all good |
| 3 | Deploy test on Vercel | ✅ | Live: k-era-facelog.vercel.app (frontend), k-era-facelog-api-five.vercel.app (backend, sin1). Health ok via rewrite. First request after deploy 2.1 s, warm 0.3–0.6 s direct, ~1.0 s through the frontend rewrite (from Myanmar). Python bundle 279 MB, auto-optimized by Vercel. Pushes to main auto-deploy both projects. |
| 4 | Face service | ✅ | 24 tests on NASA portraits (same 0.663, different 0.12–0.19). Real webcam: register range 0.28, frames 0.793 alike; scans 0.919 / 0.936 / 0.957 vs threshold 0.363. Face ~190–215 px at arm's length. Note: "turn right" barely moved (yaw +0.08), so the browser check must confirm each direction. |
| 5 | Data layer, rules, sample data | 👀 | 41 unit tests pass. Live Supabase test (`try_db.py`): 15/15, nothing left behind. 12 sample people seeded with 106 events over 7 days (Mon–Fri, ~15% late, a few forgotten check-outs). |
| 6 | Owner sign-in + roles | ✅ | Owner sign-in tested by you (live). Demo viewer: 2 h token, delete 403. Public sign-ups off; only OWNER_EMAILS accounts are owners |
| 7 | API routes + security | 👀 | All public, owner and cron routes. 88 unit tests (fake DB, real face models). Live check `try_api.py` vs real Supabase: 20/20 locally and on the deployed site, cleans up. Register limit (5/h per network) seen working |
| 8 | Liveness video component | ✅ | `LivenessCapture` + `/liveness-test`. 11 logic tests. Tested by you on webcam |
| 9 | User view: Register | ✅ | Tested by you |
| 10 | User view: Scan | ✅ | Tested by you |
| 11 | User view: Attendance list + remove my data | ✅ | `/attendance` (summary, sorted list, Sample tags, toggle, 30 s refresh) + `/attendance/remove` (face scan → "This is you" → delete). Tested with a fake camera: row, attendance and thumbnail gone; same face → "No data found". You: try both. **Change (17 Dec):** check-in only, Thailand time (`supabase/migrations/002_checkin_only_bangkok.sql`); migration run, sample history rebuilt. You: tested ✓ |
| 12 | Owner view: Dashboard | ✅ | `/owner`: summary tiles, today's table with photos (initials for samples), click a person → 7-day history (phone only for owner), 7-day stacked chart with tooltips + table view (weekends never count as absent), departments, 30 s refresh. Owner only: Remove employee, Remove all registered people. Checked as demo viewer: no delete buttons. You: sign in as owner, see yourself with photo, remove yourself. You: tested ✓ |
| 13 | Owner view: AI assistant | ✅ | `backend/assistant/` (6 read-only tools computing every number in Python; Groq loop, max 4 tool rounds, backup model; limits 5/min, 20/day per demo viewer, 300/day total), `POST /api/owner/assistant`, `/owner/assistant` chat with chips and 🔧 Tools used. 31 tests (tools on a fixed snapshot, loop with a fake model, route). `scripts/eval_assistant.py`: **10/10** on `gpt-oss-120b` (17 Dec). Groq free tier = 10 requests/min for that model: short waits are retried, then the backup model answers. You: ask your own questions. You: tested ✓ |
| 14 | Privacy, cleanup schedule, hardening | ✅ | `/privacy` (linked from the consent box and a site footer); Vercel schedule `daily-cleanup` 03:00 Thailand time → `/api/cron/cleanup` (401 without `CRON_SECRET`); `MAX_EMPLOYEES` cap (from step 7); CSP + security headers on the site (tested on a production build: camera, MediaPipe, Supabase sign-in, dashboard all fine), API headers + `no-store` on private data, API docs hidden in production; `/liveness-test` removed; git history scanned: no secrets. You: checked ✓ |
| 15 | Production launch + README | ✅ | Domains live (Cloudflare CNAMEs, proxy off): https://facelogaidemo.k-era.dev (website) and https://api.facelogaidemo.k-era.dev (API; website `BACKEND_URL` points to it, confirmed in API logs). Checked on the domain: pages, MediaPipe camera page, demo dashboard, AI. 0 real test users left to wipe. Warm scan 0.94 s server time (target < 3 s). README with screenshots, how it works, eval 10/10, limits, privacy, run and deploy. Home page: build-step notes removed, try-it hint. Person history says Absent for past days. You: full test on the domain from phone + laptop. You: tested end to end on phone + laptop ✓ (18 Dec 2026) |
