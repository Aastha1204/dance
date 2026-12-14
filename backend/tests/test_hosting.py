from app.core.config import Settings, settings


def test_hosted_postgres_urls_use_psycopg():
    for url in ("postgres://u:p@h/db", "postgresql://u:p@h/db?sslmode=require"):
        assert Settings(DATABASE_URL=url).DATABASE_URL.startswith("postgresql+psycopg://u:p@h/db")


def test_cron_needs_the_secret(client, world, monkeypatch):
    from app.services import local_scheduler

    ran = []
    monkeypatch.setattr(local_scheduler, "run_once", lambda: ran.append(1))
    assert client.get("/api/cron/reminders").status_code == 401  # no secret configured
    monkeypatch.setattr(settings, "CRON_SECRET", "test-cron-secret")
    assert client.get("/api/cron/reminders", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/cron/reminders", headers={"Authorization": "Bearer test-cron-secret"}).status_code == 200
    assert ran == [1]
