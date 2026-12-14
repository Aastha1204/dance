# Piyush Academy (Piyush Dance Classes)

Black, white and red 3D-animated operations platform for Piyush Academy. Updates go to Piyush Sir (owner) and Kunali Ma'am (co-owner and dance faculty).

A multi-branch ERP for dance businesses, database-driven and role-based. It covers branches, departments, projects, a Kanban task board, events and studios with conflict detection, employee daily updates with MP4 proof and approval, reception QR attendance, memberships and fees, notifications with WhatsApp, an AI operations assistant and analytics with CSV/PDF export.

* **Frontend:** Next.js 15 (App Router), TypeScript, Tailwind, Recharts, FullCalendar, React Hook Form + Zod. Code is in `frontend/`.
* **Backend:** FastAPI, SQLAlchemy 2, Alembic, Pydantic, Celery + Redis. Code is in `backend/`.
* **Data:** PostgreSQL (Supabase in production) with RLS policies (`supabase/rls.sql`), private storage and signed URLs.

Docs: [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Environment](docs/ENVIRONMENT.md) · [Deployment](docs/DEPLOYMENT.md) · [User manual](docs/USER_MANUAL.md) · [Sprint plan](docs/SPRINT_PLAN.md) / [log](docs/SPRINT_LOG.md)

## Run locally

Prerequisites: Docker, Python 3.11+, Node 20+.

```powershell
docker compose up -d db redis                       # Postgres :5433, Redis :6380
cd backend
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
copy .env.example .env                              # then edit: DATABASE_URL, REDIS_URL, JWT_SECRET, DEMO_PASSWORD
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m scripts.seed --reset        # demo data only; refuses to run in production
.venv\Scripts\python -m uvicorn app.main:app --port 8000
.venv\Scripts\celery -A app.workers.celery_app worker --pool=solo --loglevel=INFO   # second terminal
.venv\Scripts\celery -A app.workers.celery_app beat --loglevel=INFO                 # third terminal (scheduled automation)
```

```powershell
cd frontend; npm install; npm run dev               # http://localhost:3000 (add the port to CORS_ORIGINS if different)
```

## Demo accounts (demo/development only)

The seed creates 7 branches, 8 departments, staff, projects, tasks, events, students, batches and attendance history.
Every demo account uses the password in **`DEMO_PASSWORD`**. That password comes from your environment and is not stored in this repository.
Never set `DEMO_PASSWORD` or run the seed in production.

| Role | Email |
|---|---|
| Piyush Sir (owner) | `owner@danceflow.demo` |
| Kunali Ma'am (co-owner) | `kunali@danceflow.demo` |
| Branch manager | `manager@danceflow.demo` |
| Department head | `head@danceflow.demo` |
| Employee | `dancer@danceflow.demo` |
| Receptionist | `reception@danceflow.demo` |

## Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q          # 32 tests: permissions, workflow, scheduling, attendance, AI, exports
$env:DEMO_PASSWORD="<your demo password>"; .venv\Scripts\python -m scripts.e2e_demo   # 19-step workflow against the running API
cd ..\frontend; npx tsc --noEmit
```

## Integration modes

| Integration | Without credentials | With credentials |
|---|---|---|
| WhatsApp | **Simulator.** Messages are stored as `simulated` and labelled in the UI. They are never claimed as delivered. | Cloud API. Status comes from Meta webhooks. |
| AI assistant | **Offline engine.** A deterministic intent router calls the same permission-scoped DB tools and is labelled "offline". | Claude tool calling (`ANTHROPIC_API_KEY`). |
| Storage | Local private folder plus short-lived HMAC-signed URLs | Supabase private bucket plus signed URLs |
| Auth | Local bcrypt + JWT (`AUTH_PROVIDER=local`) | Supabase Auth (`AUTH_PROVIDER=supabase`) |
| Email | Logged as simulated | SMTP |

## Status: what is complete and what is not

These were verified locally:
* 32 backend tests pass.
* The 19-step E2E script passes against Postgres and Redis.
* The Docker image builds.
* In the browser, these flows were checked: owner dashboard, calendar (IST), Kanban, AI assistant, department-head approval, receptionist QR check-in with duplicate refusal, and the employee workspace (including mobile width).

**Incomplete or not verified. Treat these as open items:**
1. **Supabase.** The RLS policies, Supabase Auth login and Supabase Storage uploads have not been run against a live Supabase project. Only local Postgres, local auth and local storage were exercised.
2. **Live WhatsApp.** Untested; no Meta credentials. All local messages are simulated.
3. **Claude mode** of the AI assistant has not been run (no API key here). Only the offline engine was exercised.
4. **Redis-backed rate limiting and live Celery beat.** The Redis limiter (shared across API instances, with an in-memory fallback) is tested with a fake Redis and with Redis down. Beat's schedule is tested (each entry maps to a registered task and a real rule, and each rule runs clean). Neither was run against a real Redis because the Docker engine would not start on the verification machine. Check them once in your environment: `docker compose up -d redis`, start worker and beat, and watch Settings -> Automation "Last run" advance.
5. **Camera QR scanning** depends on the browser `BarcodeDetector` API (Chrome/Edge). Other browsers need a USB scanner or manual entry.
6. **Email (SMTP)** was tested against a local SMTP server, including refusing to send credentials without STARTTLS. It has not been tried against a real provider. `sent` means the SMTP server accepted the message; email has no delivery receipt.
7. **Error tracking** is optional: set `SENTRY_DSN` to enable it. It has not been tested against a real Sentry project.
8. The seeded demo videos are placeholders (0 MB). Real MP4 uploads go through the full signed-upload path.

Resolved since the first handoff: the `npm audit` advisory (PostCSS bundled in Next) is fixed with an `overrides` pin in `frontend/package.json`. `npm audit` reports 0 vulnerabilities and `next build` passes.

## WhatsApp for Piyush Sir and Kunali Ma'am

Both are owners, so both get the owner-level updates (approvals waiting, overdue work, daily summary).

1. Put their numbers in `backend/.env` (`PIYUSH_PHONE=+91...`, `KUNALI_PHONE=+91...`) and reseed, or have each person set their number and tick "Send me WhatsApp notifications" in **Settings**.
2. **Without WhatsApp Business credentials** (the default here), messages are queued, not sent. The dashboard shows a **WhatsApp outbox** with a **Send** button on each message. It opens the message in that person's own WhatsApp (a `wa.me` link, works on a phone), and the log then shows `handed_off` = "opened in WhatsApp, delivery not confirmed".
3. **For fully automatic delivery to their phones**, set the `WHATSAPP_*` variables (see `docs/DEPLOYMENT.md`). Messages are then sent by the Cloud API and statuses come from Meta.
4. Settings also has "Enable browser alerts" for pop-ups while the site is open. True push notifications on a phone's lock screen need the site on HTTPS plus a push service, which is not built yet.

## Voice commands for the calendar

Say or type e.g. "16th December 2026, 5 PM, Andheri branch, dance class" (English, Hindi or Hinglish). The system adds the event to the calendar, assigns it to the speaker, and sends reminders about a day before and about an hour before (in-app, and WhatsApp for people who opted in).

* **On the website:** the red mic button (owners, branch managers, department heads). It listens while the page is open and the screen is on ("Keep listening" keeps it on). Chrome or Edge is needed for speech; typing always works. Every created event has Undo.
* **Locked phone / website closed:** a website cannot listen in the background; browsers do not allow it. The phone's own assistant (Siri Shortcuts, Google Assistant + HTTP Shortcuts/Tasker) listens and sends the text to `POST /api/voice/command` with the personal token created in Settings -> Phone voice shortcut. The phone must be able to reach the deployed site.
* **Safety:** missing date, time or branch adds nothing and asks again. A clash with an existing booking is reported and never overwritten. Only owners, branch managers and department heads can add events this way. The token works only for this endpoint, is stored hashed, and can be revoked.
* **Limits:** the parser is rule based. It understands numbers written as digits ("5 PM", "शाम 5 बजे"), not spelled-out numbers ("पाँच"). "5 baje" with no morning/evening word is read as PM for 1 to 7 o'clock. Always read the confirmation shown or spoken back.
* Needs migration `0003` (`alembic upgrade head`); for the SQLite demo, delete `backend/demo.db` and reseed.

If a voice command names no branch, the event is saved under the first branch alphabetically and the reply says so. A missing date or time still adds nothing.
