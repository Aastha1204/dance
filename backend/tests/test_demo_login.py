from app.core.config import settings


def test_one_tap_login_is_off_by_default_and_outside_demo(client, world, monkeypatch):
    body = {"email": "owner@danceflow.demo"}
    assert client.get("/api/auth/demo-accounts").json() == []
    assert client.post("/api/auth/demo-login", json=body).status_code == 404
    monkeypatch.setattr(settings, "DEMO_ONE_CLICK_LOGIN", True)
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.post("/api/auth/demo-login", json=body).status_code == 404


def test_one_tap_login_only_for_listed_demo_accounts(client, world, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_ONE_CLICK_LOGIN", True)
    monkeypatch.setattr(settings, "APP_ENV", "demo")
    assert len(client.get("/api/auth/demo-accounts").json()) == 6
    assert client.post("/api/auth/demo-login", json={"email": "someone@real.com"}).status_code == 404
