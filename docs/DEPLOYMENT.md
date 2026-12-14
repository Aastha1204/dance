# Deployment

Target topology: **Vercel** (Next.js) → **Render** (FastAPI, Celery worker, Celery beat, Redis) → **Supabase**
(Postgres, Auth, private Storage). Other Docker hosts work the same way, because all three backend roles use `backend/Dockerfile`.

## 1. Supabase

1. Create a project. Copy the database pooler URL, `SUPABASE_URL`, the anon key, the service-role key and the JWT secret.
2. Create a **private** storage bucket named `danceflow-media`. Do not make it public. The API hands out short-lived signed URLs.
3. Migrations run on API start (`alembic upgrade head`). They create the schema (`0001`) and the RLS policies (`0002`, the same SQL as `supabase/rls.sql`).
4. Create the owner in Supabase Auth, then add the matching `organizations`, `profiles` (with `auth_user_id`) and `user_branch_roles` rows. Do **not** run the demo seed in production.

## 2. Render (backend)

1. New → Blueprint → point it at this repository. `render.yaml` creates `danceflow-api`, `danceflow-worker`, `danceflow-beat`, `danceflow-redis` and the `danceflow-shared` env group.
2. Fill in every `sync: false` secret in the env group (see `ENVIRONMENT.md`). Set `CORS_ORIGINS` to the Vercel domain and `PUBLIC_API_URL` to the API's Render URL.
3. Health check: `GET /api/health`.
4. Only the API runs migrations. The worker has `RUN_MIGRATIONS=false`. Run beat as **exactly one** instance.

## 3. Vercel (frontend)

1. Import the repo and set **Root Directory** to `frontend`.
2. Set the env var `BACKEND_URL=https://<danceflow-api>.onrender.com`.
3. Build with `npm run build` (the default). The `/api/*` rewrite in `next.config.ts` proxies to the API, so the auth cookie is first-party.

## 4. WhatsApp Cloud API

1. In Meta Business, create an app, add WhatsApp, and get a permanent system-user token and the phone number ID.
2. Webhook URL: `https://<api>/api/integrations/whatsapp/webhook`, with verify token = `WHATSAPP_VERIFY_TOKEN`. Subscribe to `messages`.
3. Get a summary template approved and set `WHATSAPP_SUMMARY_TEMPLATE`.
4. Record staff opt-in (`whatsapp_opt_in`) and phone numbers. Messages go only to opted-in users.
5. Check it from Settings → Automation & integrations → "Send test". The status shows `queued` until Meta's webhook reports `sent`, `delivered` or `read`.

## 5. Local "production-like" run

```
docker compose --profile full up --build
```

## 6. Backups and monitoring

* **Backups:** Supabase daily backups (point-in-time recovery on paid plans). Media lives in Supabase Storage, so back up the bucket separately if needed. Before a migration, take a manual `pg_dump`.
* **Health:** use Render health checks on `/api/health`, plus an external uptime monitor on the Vercel URL.
* **Logs:** the API writes structured logs to stdout, and Render keeps them. Notification delivery status is in `notification_logs`, visible under Notifications → Deliveries. AI questions are in `ai_interaction_logs`. Sensitive actions are in `audit_logs` (Settings → Audit log).
* **Automation:** Settings → Automation shows each rule's last run and result. If `last_run_at` stops advancing, beat is down.
* **Errors:** set `SENTRY_DSN` on the API and worker to send exceptions to Sentry.

## Demo on Vercel (two projects, one Neon database)

1. Create a free Postgres database (Neon). Use an empty one, for demo data only.
2. On your computer: `cd backend`, then `.venv\Scripts\python -m scripts.setup_demo_db`.
3. Vercel project 1 (Root Directory `backend`): set `APP_ENV=demo`, `AUTH_PROVIDER=local`, `DATABASE_URL`, `JWT_SECRET`, `COOKIE_SECURE=true`, `CRON_SECRET`, `DEMO_ONE_CLICK_LOGIN=true`.
4. Vercel project 2 (Root Directory `frontend`): set `BACKEND_URL` to project 1's production URL, without a trailing slash.

Limits: the free plan runs the cron only once a day (08:00 IST), so there is no automatic one-hour reminder; an external scheduler can call `/api/cron/reminders` more often with `Authorization: Bearer <CRON_SECRET>`. File uploads do not work without Supabase Storage. One-tap login lets anyone with the link sign in.
