"""PostgreSQL row level security policies (no-op on SQLite)

Revision ID: 0002
Revises: 0001
"""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[3] / "supabase" / "rls.sql"


def _raw(bind, sql: str) -> None:
    # Execute without parameter parsing so format() placeholders like %I reach PostgreSQL untouched.
    cur = bind.connection.dbapi_connection.cursor()
    cur.execute(sql)
    cur.close()


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    sql = SQL_FILE.read_text(encoding="utf-8")
    _raw(bind, sql)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    _raw(bind, """
    do $$ declare r record; begin
      for r in select schemaname, tablename, policyname from pg_policies where schemaname = 'public' loop
        execute format('drop policy if exists %I on %I.%I', r.policyname, r.schemaname, r.tablename);
      end loop;
      for r in select tablename from pg_tables where schemaname = 'public' loop
        execute format('alter table public.%I disable row level security', r.tablename);
      end loop;
    end $$;
    """)
