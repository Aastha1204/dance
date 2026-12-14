from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.core import logging as lg
from app.core.config import settings


class FakeRedis:
    def __init__(self):
        self.counts: dict[str, int] = {}

    async def incr(self, k):
        self.counts[k] = self.counts.get(k, 0) + 1
        return self.counts[k]

    async def expire(self, k, s):
        return True


class DeadRedis:
    async def incr(self, k):
        raise ConnectionError("down")


def _client(monkeypatch, redis_obj, limit=3):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", limit)
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 2)
    monkeypatch.setattr(settings, "REDIS_URL", None)  # don't build a real client
    app = Starlette(routes=[Route("/api/x", lambda r: PlainTextResponse("ok")), Route("/api/auth/login", lambda r: PlainTextResponse("ok"), methods=["GET", "POST"])])
    app.add_middleware(lg.RateLimitMiddleware)
    c = TestClient(app)
    # the middleware instance is built lazily on first request; inject the fake store afterwards
    c.get("/api/health-warmup")
    return c, app


def _mw(app):
    stack = app.middleware_stack
    while stack is not None and not isinstance(stack, lg.RateLimitMiddleware):
        stack = getattr(stack, "app", None)
    return stack


def test_shared_redis_counter_limits_and_login_is_stricter(monkeypatch):
    c, app = _client(monkeypatch, None)
    mw = _mw(app)
    mw._redis = FakeRedis()
    codes = [c.get("/api/x").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    r = c.get("/api/x")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    assert [c.post("/api/auth/login").status_code for _ in range(3)] == [200, 200, 429]


def test_falls_back_to_memory_when_redis_down(monkeypatch):
    c, app = _client(monkeypatch, None)
    mw = _mw(app)
    mw._redis = DeadRedis()
    mw.hits.clear()  # drop the warm-up request
    codes = [c.get("/api/x").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]  # still limited, API not taken down
