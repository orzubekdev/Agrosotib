from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.repositories.settings_repository import FeatureFlagRepository

Handler = Callable[[Request], Awaitable[Response]]


class SecurityHeadersMiddleware:
    """Baseline security headers (Phase 20 spec §31) — not a substitute for
    TLS termination at the reverse proxy (infra/nginx/nginx.prod.conf sets
    HSTS there too, for defense in depth), just hardening for the app
    itself. HSTS is only emitted in `environment == "production"` — sending
    `Strict-Transport-Security` over plain HTTP (every local/dev/staging
    run in this project) is harmless per spec but pointless, and forcing it
    unconditionally risks a developer's browser caching an HSTS pin for
    `localhost` from a stray earlier prod-like run.

    CSP is deliberately restrictive (`default-src 'none'`) — this process
    serves a JSON API plus `/media` static file responses, never HTML it
    renders itself, so there's no legitimate script/style/frame source to
    allow-list. A future admin/buyer frontend server (Next.js, its own
    process) needs its own, separately-tuned CSP — this one only protects
    this backend's own responses (e.g. an uploaded SVG/HTML-ish file served
    back from `/media` should never execute as a page).
    """

    def __init__(self, app: ASGIApp):
        self.app = app
        self.settings = get_settings()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))
                extra = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"content-security-policy": b"default-src 'none'; frame-ancestors 'none'",
                }
                if self.settings.environment == "production":
                    extra[b"strict-transport-security"] = (
                        b"max-age=63072000; includeSubDomains; preload"
                    )
                for key, value in extra.items():
                    headers.setdefault(key, value)
                message["headers"] = list(headers.items())
            await send(message)

        await self.app(scope, receive, send_wrapper)


class MaintenanceModeMiddleware:
    """Phase 11 spec §58 — when the `MAINTENANCE_MODE` feature flag is on,
    every request except `/health` and the admin panel's own surface
    (`/api/v1/admin/*`, so operators can turn it back off) gets a 503.
    Reopens its own short-lived DB session per check rather than depending
    on FastAPI's `get_db` (this runs before routing, outside the dependency
    graph) — one indexed PK lookup, same cost class as the rate limiter's
    per-request Redis round-trip elsewhere in this app.
    """

    _EXEMPT_PREFIXES = ("/health", "/api/v1/admin")

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].startswith(self._EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return

        db = SessionLocal()
        try:
            enabled = FeatureFlagRepository(db).is_enabled("MAINTENANCE_MODE", default=False)
        except Exception:  # noqa: BLE001 - a failed check must never take the app down
            enabled = False
        finally:
            db.close()

        if enabled:
            response = JSONResponse(
                status_code=503,
                content={
                    "success": False,
                    "error": {
                        "code": "MAINTENANCE_MODE",
                        "message": "System maintenance — please try again later",
                    },
                },
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


class RequestSizeLimitMiddleware:
    """Rejects requests whose declared Content-Length exceeds the configured
    limit before the body is ever read into memory."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length is not None and int(content_length) > self.max_bytes:
            response = JSONResponse(
                status_code=413,
                content={
                    "success": False,
                    "error": {"code": "REQUEST_TOO_LARGE", "message": "Request body too large"},
                },
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
