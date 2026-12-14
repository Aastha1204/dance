# DanceFlow AI — Architecture

DanceFlow AI is a multi-tenant ERP for dance businesses with many branches. One owner runs every
branch, department, project, event, studio, student and attendance register from one dashboard.
The system also sends notifications and answers questions with an AI assistant that reads the live database.

## 1. System overview

```
 Browser (Next.js 15, App Router, React 19, Tailwind, shadcn-style UI)
   │  same-origin  /api/*  ──(Next rewrite proxy)──►  FastAPI  (/api/*)
   │  direct upload  PUT signed URL ───────────────►  Supabase Storage (private bucket)
   │                                                   └─ or local signed-upload endpoint in dev
   ▼
 FastAPI (Python 3.11)
   ├─ core/      config, DB session, JWT auth, Principal + permission scoping, rate limit, logging
   ├─ models/    SQLAlchemy 2.0 models (UUID PKs, organization_id on every tenant table)
   ├─ routers/   one router per domain (/api/branches, /api/tasks, …)
   ├─ services/  business logic (scheduling conflicts, progress, attendance, notifications,
   │             WhatsApp, storage, analytics, AI tools)
   └─ workers/   Celery app + beat schedule (overdue detection, reminders, absence
                 reconciliation, membership expiry, daily summary, notification delivery)
        │
        ├── PostgreSQL (Supabase) ── RLS policies (supabase/rls.sql), Alembic migrations
        ├── Redis ── Celery broker/result backend
        ├── WhatsApp Business Cloud API (or the labelled simulator)
        └── Anthropic Claude API (AI Operations Assistant; offline rule engine fallback)
```

## 2. Multi-tenancy

* Every tenant table carries `organization_id`. Every query goes through `app/core/permissions.py`,
  which applies an organisation filter first and then a role-based branch, department or ownership filter.
* PostgreSQL RLS (in `supabase/rls.sql`) repeats the same rules in the database. When `DB_ENFORCE_RLS=true`
  the backend opens each request transaction with `SET LOCAL ROLE authenticated` and
  `request.jwt.claims`, so a bug in the API still cannot read another tenant's rows.

## 3. Authentication

| Mode | `AUTH_PROVIDER` | How it works |
|------|-----------------|--------------|
| Local / demo | `local` | `profiles.password_hash` (bcrypt). The backend issues an HS256 JWT. Demo passwords come from env. |
| Production | `supabase` | The backend sends the login to Supabase GoTrue (password grant) and verifies Supabase JWTs with `SUPABASE_JWT_SECRET`. It maps `sub` to `profiles.auth_user_id`. |

The token goes back in the JSON response and also as an `httpOnly`, `SameSite=Lax` cookie (`df_token`).
The frontend talks to the API same-origin through the Next.js rewrite, so it never stores the token in JS.
The browser never sees a service-role key.

## 4. Roles and scope

| Role | Data scope |
|------|------------|
| owner | whole organisation |
| branch_manager | branches listed in `user_branch_roles` |
| department_head | departments listed in `user_branch_roles.department_id` (plus read access to their branch) |
| employee | own tasks, own submissions, projects they belong to, events they are assigned to |
| receptionist | students, batches, attendance, memberships and payments of assigned branches |

`require_roles(...)` guards each endpoint. `Principal.scope_*()` helpers filter rows.

## 5. Key flows

* **Submission → approval.** An employee calls `POST /api/submissions`, then uploads media with
  `POST /api/media/upload-url` → `PUT <signed url>` → `POST /api/media/{id}/complete`. The department
  head gets a notification. On `POST /api/submissions/{id}/review` with `approve`, the task's
  `approved_pct` updates, project progress is recalculated (weighted mean of approved task progress),
  and the owner gets an aggregated in-app and WhatsApp notification.
* **Scheduling.** Event create/update checks for clashes between employee assignments and studio bookings.
  A clash returns `409` with the conflicting items. A studio clash can never be overridden. An employee
  clash can only be overridden with `allow_employee_conflicts=true`, and the override is written to the audit log.
  Recurring classes are expanded into child events, and every occurrence is checked.
* **Attendance.** Each student has a unique `qr_token`, and `POST /api/attendance/check-in` validates it.
  The check-in window runs from 30 min before the batch starts until the batch ends. A duplicate check-in
  for the same session returns `409`. Reconciliation (Celery, every 10 min) marks absences only once
  `end_time + grace_minutes` has passed in the organisation's timezone.
* **Notifications.** `services/notifications.notify()` writes in-app rows (idempotency key is unique)
  and queues `notification_logs` for WhatsApp/email. Delivery runs after commit in Celery and retries
  with exponential backoff. Without credentials, deliveries are stored with status `simulated`
  and are never shown as delivered.
* **AI assistant.** `services/ai/tools.py` defines typed, permission-scoped read tools (plus one
  write tool that needs confirmation). With `ANTHROPIC_API_KEY` set, Claude runs a tool-calling
  loop over those tools. Without it, a deterministic intent router calls the same tools.
  Every answer is built from tool output, and each interaction is logged in `ai_interaction_logs`.

## 6. Time handling

Timestamps are stored in UTC (`UTCDateTime` type decorator; timezone-aware in Postgres).
Business rules that depend on wall-clock time, such as batch times, "today" and daily summaries,
use `organizations.timezone` (default `Asia/Kolkata`).

## 7. Demo vs production

`APP_ENV=demo|development|production`. Demo accounts and seed data are created only by
`scripts/seed.py`. That script refuses to run when `APP_ENV=production`. Demo passwords come from env
(`DEMO_PASSWORD`). Simulated integrations are always labelled `SIMULATED` in the UI and in the logs.
