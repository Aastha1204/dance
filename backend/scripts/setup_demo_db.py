"""Create the tables and demo data in an online Postgres database (for the Vercel demo).

    cd backend
    python -m scripts.setup_demo_db

It asks for the connection string without showing it, and reads DEMO_PASSWORD from backend/.env.
Run it once, on an empty database. Real phone numbers are not copied, because the demo link is public.
"""
import getpass
import os
import sys


def main() -> None:
    url = getpass.getpass("Paste the Postgres connection string, then press Enter: ").strip()
    if not url.startswith("postgres"):
        sys.exit("That is not a Postgres connection string (it should start with postgresql://).")
    # must be set before the app is imported
    os.environ.update({"DATABASE_URL": url, "REDIS_URL": "", "APP_ENV": "demo", "PIYUSH_PHONE": "", "KUNALI_PHONE": ""})

    from alembic import command
    from alembic.config import Config

    import app.models  # noqa: F401  (registers all tables)
    from app.core.db import Base, engine
    from scripts import seed

    print("Creating tables...")
    Base.metadata.create_all(engine)
    command.stamp(Config("alembic.ini"), "head")
    print("Adding demo data (this can take a few minutes over the internet)...")
    sys.argv = [sys.argv[0]]
    seed.main()
    print("Done. Use the same connection string as DATABASE_URL on Vercel.")


if __name__ == "__main__":
    main()
