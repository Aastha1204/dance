import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.db import engine
from app.core.logging import RateLimitMiddleware, RequestContextMiddleware, configure_logging, init_error_tracking
from app.routers import auth, events, media, org, students, studios, system, voice, work
from app.services import local_scheduler

configure_logging()
init_error_tracking()
log = logging.getLogger("danceflow")



@asynccontextmanager
async def lifespan(app: FastAPI):
    local = not settings.REDIS_URL and not settings.VERCEL and settings.APP_ENV == "demo"
    if local:
        local_scheduler.start()
    yield
    if local:
        local_scheduler.stop()


app = FastAPI(
    lifespan=lifespan,
    title="Piyush Academy API",
    version="1.0.0",
    description="Multi-branch dance business ERP. All endpoints except /api/auth/login, /api/health and the WhatsApp webhook "
                "require a Bearer token (or the df_token cookie). Send `X-Branch-Id` to scope results to one branch.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Branch-Id", "X-Request-Id", "x-upsert"],
)

for r in (auth, org, events, work, media, students, studios, system, voice):
    app.include_router(r.router)


@app.exception_handler(IntegrityError)
async def integrity_handler(request: Request, exc: IntegrityError):
    log.warning("integrity error: %s", exc.orig)
    return JSONResponse({"detail": "Conflicting or duplicate data (constraint violated)"}, status_code=409)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/api/cron/reminders", include_in_schema=False)
def cron_reminders(request: Request):
    """For hosts without a background worker: Vercel Cron (or any scheduler) calls this with the secret."""
    sent = request.headers.get("authorization", "")
    if not settings.CRON_SECRET or not hmac.compare_digest(sent.encode(), f"Bearer {settings.CRON_SECRET}".encode()):
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    local_scheduler.run_once()
    return {"ok": True}


@app.get("/api/health", tags=["health"])
def health():
    with engine.connect() as c:
        c.execute(text("select 1"))
    return {"status": "ok", "env": settings.APP_ENV, "whatsapp": "live" if settings.whatsapp_live else "simulator",
            "ai": "claude" if settings.ANTHROPIC_API_KEY else "offline", "workers": "celery+redis" if settings.REDIS_URL else "inline"}
