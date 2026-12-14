import json
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import DateTime, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy.types import TypeDecorator

from app.core.config import settings


class UTCDateTime(TypeDecorator):
    """Stores datetimes as UTC and always returns tz-aware UTC values (also on SQLite)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime not allowed; attach a timezone")
        value = value.astimezone(timezone.utc)
        if dialect.name == "sqlite":
            return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# prepare_threshold=None: hosted connection poolers (Neon, Supabase) do not support server-side prepared statements.
connect_args = {"check_same_thread": False} if settings.is_sqlite else {"prepare_threshold": None}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, pool_pre_ping=True, future=True,
                       **({"poolclass": NullPool} if settings.VERCEL else {}))

if settings.is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def apply_rls_context(db: Session, auth_user_id: str, org_id: uuid.UUID, role: str) -> None:
    """Postgres only: make RLS policies apply to this transaction."""
    if settings.is_sqlite or not settings.DB_ENFORCE_RLS:
        return
    claims = json.dumps({"sub": auth_user_id, "role": "authenticated", "org_id": str(org_id), "app_role": role})
    db.execute(text("select set_config('request.jwt.claims', :c, true)"), {"c": claims})
    db.execute(text("set local role authenticated"))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
