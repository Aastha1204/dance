# Sprint log

The plan is in `SPRINT_PLAN.md`. Each entry lists what was built, the database and API changes, how it was tested, and how to verify it. "Verified" means run on this machine against Postgres 16 + Redis 7 (docker), the FastAPI API and the Next.js dev server.

## Sprint 1 — Foundation & UI
* **Built:** Next.js 15 App Router, Tailwind v4 dark theme, shared UI kit (`src/components/ui.tsx`), role-filtered sidebar, branch switcher, API client (`src/lib/api.ts`) with 401 redirect and `X-Branch-Id` header.
* **Verify:** `npm --prefix frontend run dev`, then log in and check the nav changes by role. Typecheck: `npx tsc --noEmit` passes.

## Sprint 2 — Database, auth, RLS
* **DB:** `alembic/versions/0001_initial_schema.py` (organisations, branches, departments, profiles, roles, projects, tasks, events, studios, students, batches, attendance, memberships, payments, media, submissions, notifications, logs, audit). `0002_rls_policies.py` (the same SQL as `supabase/rls.sql`).
* **API:** `/api/auth/login|logout|me|change-password`. Principal-based scoping lives in `app/core/permissions.py`.
* **Tests:** `tests/test_auth_permissions.py`: tenant isolation, manager branch scope, `X-Branch-Id` escalation is refused, role guards, department scope, employees see only their own tasks.
* **Fix found by tests:** an owner of org A could create a project in org B's branch. Owner branch checks are now restricted to the owner's own organisation.
* **Not verified:** the RLS policies against a live Supabase project (applied and exercised only on local Postgres).

## Sprint 3 — Owner dashboard & branches
* **API:** `/api/analytics/*` (KPIs, branch performance, insights, trends, approvals, expiring memberships), plus branch and department CRUD.
* **Fixes:** the pending-approval KPI used the length of a limited list (12 vs 10), so it now counts in SQL. Expiring-membership items now include `student_id`.
* **Verify:** owner dashboard numbers match the SQL counts. There are no hardcoded metrics.

## Sprint 4 — Events & scheduling
* **API:** `/api/events` CRUD, `/api/events/check-conflicts`, weekly recurrence with `apply_to_series`, milestones.
* **Tests:** a studio conflict is never overridden, an employee override is audited, and recurrence expansion works.
* **UI fix:** the calendar showed UTC. It now uses the `@fullcalendar/luxon3` plugin with `timeZone="Asia/Kolkata"`, verified in the browser.

## Sprint 5 — Projects & tasks
* Projects, members, milestones, tasks with Kanban drag-and-drop (optimistic PATCH), comments, history, and overdue detection (Celery every 15 min).

## Sprint 6 — Employee workspace & MP4
* Signed upload flow: `upload-url` → `PUT` → `complete`. MIME type, size and the MP4 `ftyp` box are validated server-side.
* **Tests:** 415/413/bad-signature/bad-token cases. Approval updates task and project progress (37.5% case), and notifications fan out.
* **Browser-verified:** the department head approved a Sangeet submission, and the queue is scoped to their department.

## Sprint 7 — Reception & attendance
* Students, batches, memberships and payments. QR check-in with window and late rules, duplicate prevention, manual marking with correction reasons, and reconciliation that waits for the window to close.
* **Tests:** window/late/duplicate, reconcile timing, corrections, and validation for minors.
* **Browser-verified:** receptionist checked a student into Evening Contemporary, and a second scan was refused as a duplicate.

## Sprint 8 — Notifications & WhatsApp
* Idempotent `notify()`, Celery delivery with retries, WhatsApp Cloud API client, a simulator when credentials are missing, and webhook verify plus HMAC signature check.
* **Tests:** webhook verify/signature and notify idempotency.
* **Not verified:** live WhatsApp delivery (no Meta credentials). All local messages are `simulated`, and the UI says so.

## Sprint 9 — AI Operations Assistant
* Typed, permission-scoped tools. The Claude tool-calling loop needs `ANTHROPIC_API_KEY`. Without it, an offline intent engine calls the same tools. Write actions need confirmation, and every interaction is logged.
* **Tests:** offline answers are scoped per role, logs are written, and bad tool args are rejected.
* **UI fix:** the assistant page crashed because an expression-bodied `useEffect` returned the Promise that Chrome's `scrollIntoView` now returns. All such effects were converted to block bodies.
* **Not verified:** Claude mode (no API key on this machine).

## Sprint 10 — Testing, security, deploy
* **Backend tests:** `25 passed` (`cd backend && .venv/Scripts/python -m pytest -q`).
* **End-to-end:** `scripts/e2e_demo.py` runs all 19 workflow steps against the running API, and all pass.
* **Deploy:** `backend/Dockerfile` (built and smoke-imported locally), `render.yaml` (api/worker/beat/redis plus a shared env group), Vercel notes, and `docker-compose.yml --profile full`.
* **Security:** httpOnly cookie, rate limiting on login and the API, audit log, security headers in `next.config.ts`, and no secrets in the frontend.

## Follow-up hardening
* **Rate limiter:** Redis fixed-window counter shared across instances, with an in-memory fallback. `tests/test_rate_limit.py` covers the limit, the stricter login limit, and Redis being down.
* **Beat:** `test_beat_schedule_points_at_real_tasks_and_rules` checks every schedule entry and that every automation rule is scheduled and runs clean. Not run against live Redis (Docker engine would not start).
* **Email:** SMTP sender now negotiates STARTTLS or SSL and refuses to send credentials unencrypted. `tests/test_email.py` talks to a local fake SMTP server.
* **Error tracking:** optional Sentry (`SENTRY_DSN`) in the API and Celery.
* **Security audit:** `npm audit` went from 2 findings (PostCSS inside Next) to 0 through an `overrides` pin. `next build` and `tsc` pass.
* **Tests:** 32 passed.
