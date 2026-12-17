# K-Era FaceLog · face-recognition attendance demo

**Live:** https://facelogaidemo.k-era.dev

A small, deployed web app for one demo company. Staff register their face with a short **liveness video**, then **scan to check in**. The owner gets a **dashboard** and an **AI assistant** that answers attendance questions in **English or Burmese**. Everything a visitor registers is deleted after 7 days, or right away with *Remove my data*.

| | |
|---|---|
| ![Home](docs/screenshots/home.jpg) | ![Attendance list](docs/screenshots/attendance.jpg) |
| ![Owner dashboard](docs/screenshots/owner-dashboard.jpg) | ![AI assistant](docs/screenshots/ai-assistant.jpg) |

## Try it

1. **Register** (`/register`): agree to the consent text, follow the camera prompts (look straight, blink, turn left and right), then type your name and department.
2. **Scan** (`/scan`): look at the camera and blink. The first scan of the day is your check-in: *on time* until 09:10 Thailand time, *late* after that. Later scans that day record nothing.
3. **Attendance** (`/attendance`): find yourself on today's public list (names, departments and times only).
4. **Remove my data**: scan your face, confirm, and everything about you is deleted.
5. **Owner view** (`/owner`): press **Try owner view** to see the dashboard and ask the AI without an account. Demo viewers can't delete anything.

The made-up **Golden Lotus Trading** company (rows marked *Sample*) has a rolling 7-day history, so the dashboard and AI always have data.

## Two views

| User view (public) | Owner view (signed in, or "Try owner view") |
|---|---|
| Register with liveness video | Summary, today's table with face thumbnails |
| Scan to check in | Per-person 7-day history, 7-day chart, departments |
| Public attendance list (no photos, no phones) | AI assistant (English and Burmese) |
| Remove my data (face-verified) | Owner only: remove an employee, remove all registered people |

## How it works

```
Browser (Next.js 16)                         Vercel                          Supabase
 MediaPipe Face Landmarker   ── /api/* ──►  FastAPI (Python 3.13)   ──►   Postgres + pgvector
 blink + head-turn steps        (rewrite,    OpenCV YuNet + SFace          private thumbnail bucket
 sends 2–4 still frames         same origin) Groq tool-calling loop        Auth (owner sign-in)
```

- **Same origin:** the browser only talks to the website. Next.js forwards `/api/*` to the backend, so there is no CORS and the backend URL isn't public. All data goes through the backend; the browser holds only Supabase's public key, used for owner sign-in.
- **Face matching (server):** OpenCV **YuNet** finds the face and **SFace** turns it into a 128-number vector. A scan matches the closest registered vector in **pgvector** if the cosine similarity is ≥ **0.363** (OpenCV's recommended threshold for SFace). Registering a face that already matches someone is refused.
- **Liveness (two layers):**
  - **In the browser**, MediaPipe Face Landmarker runs on the live camera. It checks blinks with its blendshape scores and head turns with the nose's offset from the eyes. Register asks for *straight → blink → left / right (random order) → straight*; scan asks for *straight → blink → straight*. Only a few still frames are sent; **the video never leaves the device**.
  - **On the server**, the frames must show exactly one face, big enough, not identical copies, and (for register) a real spread of head angles.
- **Check-in rules:** one check-in per day, in Asia/Bangkok time; work starts 09:00 with 10 minutes' grace. A Postgres view gives one row per person per day, and the dashboard, list and AI all read from it.
- **Scan speed:** about **0.9 s** server time for a warm scan on Vercel (upload, detection, matching, database), measured on 17 Dec 2026.

### AI assistant

The AI never writes SQL and never sees faces, photos, vectors or phone numbers. It calls **6 fixed, read-only tools** (day summary, list people, find employee, one person's attendance, department stats, late ranking). The tools compute every number in Python from the last 7 days; the model only picks tools and phrases the answer.

- Model: Groq **`openai/gpt-oss-120b`**, temperature 0, at most 4 tool rounds. If it fails or hits its limit, the backup **`gpt-oss-20b`** answers.
- It replies in the language of the question and keeps names in English letters, so they match the dashboard. Each answer shows **🔧 Tools used**.
- Name matching ignores Ko / Ma / U / Daw and small typos, and asks which person if a name is ambiguous.
- **Eval:** `backend/scripts/eval_assistant.py` asks 10 fixed questions (7 English, 3 Burmese) and checks each answer against facts computed from the same data. Score: **10/10** (17 Dec 2026).
- Limits: 5 questions a minute per session, 20 a day per demo viewer, 300 a day in total.

## Privacy and safety

See the [privacy page](https://facelogaidemo.k-era.dev/privacy). In short:
- It stores a face vector, a 160×160 thumbnail in a private bucket, what you type, and your check-ins. It never stores video.
- **Auto-delete after 7 days:** a Vercel schedule runs `/api/cron/cleanup` every night at 03:00 Thailand time, protected by `CRON_SECRET`. You can also delete everything yourself at any time.
- Row Level Security is on with no policies, so the public key can read nothing.
- Rate limits are per network and store a salted hash of the IP, never the IP itself.
- There are upload size limits and a cap of 200 registered people.
- Security headers: a CSP (WebAssembly allowed for MediaPipe), no framing, camera allowed only for this site, HSTS; `no-store` on private API data. The API docs are off in production.

### Known limits (it's a demo)

- **Spoofing:** the liveness check stops simple photo attacks, but it is not certified anti-spoofing. A determined attacker (a good video replay, or swapping in a photo after the blink) could pass. The full version would add a trained anti-spoof model such as MiniFASNet.
- **Groq free tier:** 10 requests a minute for the main model (a question needs about 2). When it's busy the backup model answers, a little less carefully.
- **One Supabase project** serves local development and production (the free plan allows two per account).
- The interface is in English; only the AI answers in Burmese.

## Run it locally

You need Python 3.13, Node 24, and a free [Supabase](https://supabase.com) project.

1. **Database:** in the Supabase SQL Editor, run [`supabase/schema.sql`](supabase/schema.sql). Create the owner user under Authentication → Users, and turn off public sign-ups.
2. **Backend:**
   ```powershell
   cd backend
   py -3.13 -m venv .venv
   .venv\Scripts\pip install -r requirements-dev.txt
   copy .env.example .env   # then fill in the values (see the comments)
   .venv\Scripts\python scripts\seed_sample.py
   .venv\Scripts\python -m uvicorn main:app --reload --port 8000
   ```
   The face models are committed in `backend/models/`.
3. **Frontend:**
   ```powershell
   cd frontend
   npm install
   copy .env.example .env.local   # Supabase URL + publishable key; BACKEND_URL=http://localhost:8000
   npm run dev
   ```
   Open http://localhost:3000. MediaPipe's files are copied into `public/mediapipe` automatically.

**Checks:**

| What | Command |
|---|---|
| Backend tests (123) | `cd backend; .venv\Scripts\pytest -q` |
| Frontend tests (11) | `cd frontend; npm test` |
| Lint and types | `ruff check .` · `npm run lint` · `npm run typecheck` |
| End-to-end against a running API | `scripts\try_api.py` (20 checks) |
| AI eval | `scripts\eval_assistant.py` (needs `GROQ_API_KEY`) |

GitHub Actions runs lint, tests and a build on every push.

## Deploy

There are two Vercel projects from this one repo:

| Project | Root | Environment variables |
|---|---|---|
| API · `api.facelogaidemo.k-era.dev` | `backend/` (FastAPI, auto-detected; region `sin1`; the cleanup schedule is in `backend/vercel.json`) | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OWNER_EMAILS`, `TOKEN_SECRET`, `CRON_SECRET`, `GROQ_API_KEY` |
| Website · `facelogaidemo.k-era.dev` | `frontend/` (Next.js) | `BACKEND_URL` (`https://api.facelogaidemo.k-era.dev`), `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` |

Pushing to `main` deploys both. Each domain is a Cloudflare CNAME to Vercel with Cloudflare's proxy off (Vercel issues the HTTPS certificates). Visitors only use the website domain; it forwards `/api/*` to the API domain.

## Docs

- [PROJECT_PLAN.md](PROJECT_PLAN.md): goals, decisions, the step-by-step build and its progress.
- [ARCHITECTURE.md](ARCHITECTURE.md): views, data model, API, flows and the AI design.
