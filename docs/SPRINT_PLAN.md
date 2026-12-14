# Sprint Plan

| # | Sprint | Scope | Status |
|---|--------|-------|--------|
| 1 | Foundation & UI | Next.js app, design system, layout/sidebar, branch switcher, API client | Done |
| 2 | Database, auth, RLS | SQLAlchemy models, Alembic migration, Supabase SQL + RLS, JWT auth, Principal scoping | Done (RLS SQL not run against live Supabase, see SPRINT_LOG) |
| 3 | Owner dashboard & branches | KPI/analytics APIs, branch CRUD, branch detail, department CRUD | Done |
| 4 | Events & scheduling | Event CRUD, FullCalendar, conflict detection, recurrence, reminders | Done |
| 5 | Projects & tasks | Projects, milestones, members, Kanban/list, comments, history, overdue detection | Done |
| 6 | Employee workspace & MP4 | Workspace, daily update form, signed uploads, review/approval flow | Done |
| 7 | Reception & attendance | Students, batches, memberships, payments, QR check-in, manual marking, corrections, reconciliation | Done |
| 8 | Notifications & WhatsApp | Notification centre, preferences, Celery delivery, WhatsApp Cloud API + simulator, webhook | Done |
| 9 | AI Operations Assistant | Tools, Claude tool loop, offline engine, daily summary, logs | Done |
| 10 | Testing, security, deploy | pytest suite, rate limits, audit, Dockerfiles, render.yaml, vercel, docs | Done |

See `SPRINT_LOG.md` for each sprint's report: files, DB changes, APIs, tests and how to verify.
