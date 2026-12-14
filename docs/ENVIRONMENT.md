# Environment guide

Secrets live only in environment variables. `backend/.env` and `frontend/.env.local` are git-ignored.
Copy `backend/.env.example` and `frontend/.env.example` to start.

## Backend (`backend/.env`)

| Variable | Required | Notes |
|---|---|---|
| `APP_ENV` | yes | `development`, `demo`, `test` or `production`. Production refuses weak `JWT_SECRET`s, and the seed script refuses to run in production. |
| `DATABASE_URL` | yes | `postgresql+psycopg://…`. Supabase: use the pooler connection string. Local docker: `postgresql+psycopg://danceflow:danceflow_local_only@localhost:5433/danceflow`. |
| `DB_ENFORCE_RLS` | prod | `true` runs each request as the `authenticated` role with JWT claims, so the Postgres RLS policies apply on top of the API checks. |
| `REDIS_URL` | prod | Celery broker. If it is unset, jobs run inline. That is for dev only, and you get no scheduled automation. |
| `CORS_ORIGINS` | yes | Comma-separated frontend origins. Direct uploads in local mode need the frontend origin here. |
| `PUBLIC_API_URL` | yes | Public base URL of the API. Local signed upload URLs are built from it. |
| `AUTH_PROVIDER` | yes | `local` (bcrypt + backend JWT) or `supabase` (Supabase Auth password grant + JWT verification). |
| `JWT_SECRET` | yes | 32+ random characters. |
| `JWT_EXPIRE_MINUTES` | no | Default 720. |
| `COOKIE_SECURE` | prod | `true` behind HTTPS. |
| `DEMO_PASSWORD` | demo only | Password given to every seeded demo account. Never set it in production. |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | supabase | Backend only. |
| `SUPABASE_SERVICE_ROLE_KEY` | supabase storage | **Backend only. Never put it in the frontend or in any `NEXT_PUBLIC_*` variable.** |
| `SUPABASE_JWT_SECRET` | supabase auth | Used to verify Supabase-issued JWTs. |
| `STORAGE_BUCKET` | no | Private bucket name (default `danceflow-media`). If Supabase is not configured, files go to `LOCAL_MEDIA_DIR` and are served via short-lived signed URLs. |
| `MAX_VIDEO_MB` / `MAX_IMAGE_MB` / `MAX_DOC_MB` | no | Upload limits (defaults 500 / 15 / 25). |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | live WhatsApp | If either is missing, the **simulator** is used. Simulated messages are stored with status `simulated` and are never reported as delivered. |
| `WHATSAPP_APP_SECRET` | live WhatsApp | Verifies the `X-Hub-Signature-256` of webhook calls. |
| `WHATSAPP_VERIFY_TOKEN` | live WhatsApp | Webhook subscription verify token. |
| `WHATSAPP_SUMMARY_TEMPLATE` | live WhatsApp | An approved template name, needed for business-initiated messages outside the 24h window. |
| `SMTP_*` | optional | Without SMTP, email notifications are logged as simulated. Uses STARTTLS (or SSL on port 465) and refuses to send a login over an unencrypted connection. |
| `ANTHROPIC_API_KEY` | optional | Turns on the Claude tool-calling assistant. Without it, an offline intent engine calls the same permission-scoped tools and is labelled "offline". |
| `AI_MODEL`, `AI_EFFORT` | no | Defaults `claude-opus-5-5`, `medium`. |
| `ATTENDANCE_GRACE_MINUTES`, `LATE_AFTER_MINUTES` | no | Attendance window rules (defaults 15 / 10). |
| `RATE_LIMIT_PER_MINUTE`, `LOGIN_RATE_LIMIT_PER_MINUTE` | no | Per-IP limits. Shared through Redis when `REDIS_URL` is set; per-process in memory otherwise or if Redis is down. |
| `SENTRY_DSN`, `SENTRY_TRACES_SAMPLE_RATE` | no | Unset = error tracking off. |

## Frontend (`frontend/.env.local`)

| Variable | Notes |
|---|---|
| `BACKEND_URL` | Server-side only. Next.js rewrites `/api/*` to it, so the auth cookie stays same-origin. |

The frontend holds no API secrets. It has no `NEXT_PUBLIC_*` secrets, and the browser never sees service-role or provider keys.

## Demo vs production

| | Demo / development | Production |
|---|---|---|
| Data | `python -m scripts.seed` (fake data) | Real data only. The seed refuses to run. |
| Logins | Seeded `*@danceflow.demo` accounts, password = `DEMO_PASSWORD` | Supabase Auth users |
| Integrations | Simulator badges shown in the sidebar | Live, once credentials are set |

## Event WhatsApp template

`WHATSAPP_EVENT_TEMPLATE` = name of one approved template (language English) with the body:
`Piyush Academy reminder: {{1}} on {{2}} at {{3}}. Please be on time.`
It is used for new events and for both reminders. Without it, live WhatsApp sends free-form text, which Meta only accepts within 24 hours of the person's last message.
Without Redis (demo), the API runs the reminder jobs itself every 5 minutes while it is running.
