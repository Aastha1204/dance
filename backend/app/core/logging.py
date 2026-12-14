import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for key in ("request_id", "path", "method", "status", "duration_ms", "user"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.LOG_LEVEL)
    logging.getLogger("uvicorn.access").disabled = True


log = logging.getLogger("danceflow.http")


def init_error_tracking() -> bool:
    """Enable Sentry only when SENTRY_DSN is set. No request bodies or user identifiers are attached by this code."""
    if not settings.SENTRY_DSN:
        return False
    import sentry_sdk

    sentry_sdk.init(dsn=settings.SENTRY_DSN, environment=settings.APP_ENV,
                    traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE)
    return True


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        start = time.perf_counter()
        response = await call_next(request)
        dur = round((time.perf_counter() - start) * 1000, 1)
        response.headers["x-request-id"] = rid
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["referrer-policy"] = "strict-origin-when-cross-origin"
        response.headers["x-frame-options"] = "DENY"
        principal = getattr(request.state, "principal", None)
        log.info(
            "request",
            extra={"request_id": rid, "path": request.url.path, "method": request.method, "status": response.status_code,
                   "duration_ms": dur, "user": str(principal.id) if principal else None},
        )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-client-IP limiter.

    With REDIS_URL set it uses a shared fixed-window counter in Redis (correct across several API
    instances). Without Redis, or if Redis is unreachable, it falls back to a per-process sliding window.
    """

    def __init__(self, app):
        super().__init__(app)
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = Lock()
        self._redis = None
        if settings.REDIS_URL:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(settings.REDIS_URL, socket_timeout=0.5, socket_connect_timeout=0.5)

    async def _redis_hit(self, key: str, limit: int) -> int | None:
        """Return seconds to wait if over the limit, 0 if allowed, None if Redis is unavailable."""
        try:
            window = int(time.time() // 60)
            rkey = f"rl:{key}:{window}"
            n = await self._redis.incr(rkey)
            if n == 1:
                await self._redis.expire(rkey, 70)
            return 0 if n <= limit else 60 - int(time.time() % 60)
        except Exception:  # noqa: BLE001 - never take the API down because the limiter store is down
            log.warning("rate limiter redis unavailable, using in-memory fallback")
            return None

    def _memory_hit(self, key: str, limit: int) -> int:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= limit:
                return int(60 - (now - q[0])) + 1
            q.append(now)
        return 0

    async def dispatch(self, request: Request, call_next):
        if settings.APP_ENV == "test" or not request.url.path.startswith("/api"):
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        is_login = request.url.path == "/api/auth/login"
        limit = settings.LOGIN_RATE_LIMIT_PER_MINUTE if is_login else settings.RATE_LIMIT_PER_MINUTE
        key = f"{ip}:{'login' if is_login else 'api'}"
        retry = await self._redis_hit(key, limit) if self._redis else None
        if retry is None:
            retry = self._memory_hit(key, limit)
        if retry:
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"retry-after": str(retry)})
        return await call_next(request)
