from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Piyush Academy"
    APP_ENV: Literal["demo", "development", "test", "production"] = "demo"
    LOG_LEVEL: str = "INFO"

    # Database: postgresql+psycopg://... in production (Supabase), sqlite for local demo/tests
    DATABASE_URL: str = "sqlite:///./danceflow.db"
    DB_ENFORCE_RLS: bool = False  # Postgres only: run each request as role `authenticated` with JWT claims
    CRON_SECRET: str | None = None  # protects /api/cron/reminders (Vercel Cron or an external scheduler)
    VERCEL: str | None = None  # set by Vercel itself; serverless has no background threads or connection pool

    @field_validator("DATABASE_URL")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Hosts such as Neon and Supabase hand out postgres:// URLs; use the installed psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    # Auth
    AUTH_PROVIDER: Literal["local", "supabase"] = "local"
    JWT_SECRET: str = "dev-only-change-me-please-32-bytes-min!!"
    JWT_EXPIRE_MINUTES: int = 60 * 12
    COOKIE_SECURE: bool = False
    DEMO_PASSWORD: str | None = None  # used only by scripts/seed.py
    DEMO_ONE_CLICK_LOGIN: bool = False  # password-less sign-in for seeded demo accounts; ignored unless APP_ENV=demo

    # Supabase
    SUPABASE_URL: str | None = None
    SUPABASE_ANON_KEY: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None  # backend only, never sent to browser
    SUPABASE_JWT_SECRET: str | None = None
    STORAGE_BUCKET: str = "danceflow-media"

    # Uploads
    MAX_VIDEO_MB: int = 500
    MAX_IMAGE_MB: int = 15
    MAX_DOC_MB: int = 25
    LOCAL_MEDIA_DIR: str = "./media_store"
    PUBLIC_API_URL: str = "http://localhost:8000"  # used to build local signed upload URLs

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000"

    # Celery / Redis
    REDIS_URL: str | None = None  # when unset, tasks run eagerly in-process

    # WhatsApp Business Cloud API
    WHATSAPP_ACCESS_TOKEN: str | None = None
    WHATSAPP_PHONE_NUMBER_ID: str | None = None
    WHATSAPP_APP_SECRET: str | None = None
    WHATSAPP_VERIFY_TOKEN: str | None = None
    WHATSAPP_API_VERSION: str = "v21.0"
    WHATSAPP_EVENT_TEMPLATE: str | None = None  # the one approved template used for every event message
    WHATSAPP_SUMMARY_TEMPLATE: str | None = None  # approved template name for business-initiated summary

    # Email (SMTP) - optional
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "Piyush Academy <no-reply@piyushacademy.local>"

    # AI
    ANTHROPIC_API_KEY: str | None = None
    AI_MODEL: str = "claude-opus-5-5"
    AI_EFFORT: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    AI_MAX_TOOL_ROUNDS: int = 6

    # Demo recipients for WhatsApp (E.164, e.g. +919876543210). Read by scripts/seed.py only.
    PIYUSH_PHONE: str | None = None
    KUNALI_PHONE: str | None = None

    # Error tracking (optional)
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0

    # Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 240
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10

    # Automation
    ATTENDANCE_GRACE_MINUTES: int = 15
    LATE_AFTER_MINUTES: int = 10
    DEADLINE_REMINDER_HOURS: int = 24

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def whatsapp_live(self) -> bool:
        return bool(self.WHATSAPP_ACCESS_TOKEN and self.WHATSAPP_PHONE_NUMBER_ID)

    @property
    def supabase_storage(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production:
        if "dev-only" in s.JWT_SECRET or len(s.JWT_SECRET) < 32:
            raise RuntimeError("JWT_SECRET must be set to a strong secret in production")
        if s.is_sqlite:
            raise RuntimeError("SQLite is not allowed in production; set DATABASE_URL to Postgres")
    return s


settings = get_settings()
