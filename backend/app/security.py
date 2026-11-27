"""Security middleware and dependencies: rate limiting, security headers, body size limit, role-based API keys."""
from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import Settings, get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window, per-client-IP limiter (in-memory; suitable for a single instance)."""

    def __init__(self, app, limit_per_minute: int):
        super().__init__(app)
        self.limit = limit_per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith("/api") or request.url.path == "/api/health":
            return await call_next(request)
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(60 - (now - q[0])) + 1
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": str(retry)})
            q.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_bytes: int):
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > self.max_bytes:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        return await call_next(request)


def _match(given: str | None, expected) -> bool:
    exp = expected.get_secret_value() if expected else ""
    return bool(exp) and bool(given) and secrets.compare_digest(given.encode(), exp.encode())


def _role(x_api_key: str | None, settings: Settings) -> str:
    if settings.app_mode == "demo":
        return "demo"
    if not (settings.operator_api_key and settings.reviewer_api_key):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Server misconfigured: OPERATOR_API_KEY and REVIEWER_API_KEY are required in production mode")
    if _match(x_api_key, settings.reviewer_api_key):
        return "reviewer"
    if _match(x_api_key, settings.operator_api_key):
        return "operator"
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key", headers={"WWW-Authenticate": "ApiKey"})


def require_operator(x_api_key: str | None = Header(default=None), settings: Settings = Depends(get_settings)) -> str:
    """Read access and operational writes (import, score, draft, sync). Reviewers may also do these."""
    return _role(x_api_key, settings)


def require_reviewer(x_api_key: str | None = Header(default=None), settings: Settings = Depends(get_settings)) -> str:
    """Approving or rejecting outreach is restricted to the reviewer key (separation of duties)."""
    role = _role(x_api_key, settings)
    if role not in ("demo", "reviewer"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a reviewer may approve or reject outreach")
    return role


def require_webhook(x_webhook_secret: str | None = Header(default=None), settings: Settings = Depends(get_settings)) -> str:
    if settings.app_mode == "demo" and not settings.webhook_secret:
        return "demo"
    if not _match(x_webhook_secret, settings.webhook_secret):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing webhook secret")
    return "webhook"
