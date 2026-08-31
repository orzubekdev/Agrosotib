import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import api_router
from app.core import realtime_hooks
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.core.middleware import (
    MaintenanceModeMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.redis import redis_client
from app.core.ws_manager import set_main_loop

logger = logging.getLogger("agrosotib.startup")
settings = get_settings()

# Phase 20 spec §165/§191 — a production boot with a still-default secret
# is exactly the "hardcoded secrets in prod" failure mode this phase's
# quality gate exists to catch; refuse to start rather than serve traffic
# under a guessable JWT/webhook secret. Never fires in dev/staging (the
# defaults exist precisely so those environments work with zero setup).
if settings.environment == "production":
    _insecure_defaults = {
        "jwt_secret_key": "change-me",
        "payment_webhook_secret": "change-me-webhook-secret",
    }
    _still_default = [
        name for name, default in _insecure_defaults.items() if getattr(settings, name) == default
    ]
    if _still_default:
        raise RuntimeError(
            "Refusing to start in production with default secret(s): "
            f"{', '.join(_still_default)}. Set real values via environment variables."
        )

app = FastAPI(title="Agrosotib API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(MaintenanceModeMiddleware)
app.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)

app.include_router(api_router)

if settings.storage_backend == "local":
    media_root = Path(settings.media_root)
    media_root.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=media_root), name="media")


@app.on_event("startup")
async def _startup() -> None:
    # Realtime WebSocket broadcasts are scheduled from synchronous service
    # code via `asyncio.run_coroutine_threadsafe` — it needs a reference to
    # the loop the API server is actually running on (see
    # app/core/ws_manager.py's module docstring).
    set_main_loop(asyncio.get_running_loop())
    realtime_hooks.register()


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"success": False, "error": {"code": code, "message": message}},
    )


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.status_code, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error_response(422, "VALIDATION_ERROR", "Invalid request data")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error_response(exc.status_code, "HTTP_ERROR", str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Phase 20 spec §27/§165 — every *known* failure mode already raises an
    `AppError` subclass with its own code (see `app/core/exceptions.py`);
    this is the backstop for a genuine bug. The real exception is logged
    server-side with a stack trace (`exc_info=True`) for triage — never
    returned to the client, which only ever sees the generic envelope. A
    500 here is exactly what production 5xx-rate alerting (see the repo
    root's SECURITY.md) is meant to catch."""
    logger.error("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
    return _error_response(500, "INTERNAL_ERROR", "An unexpected error occurred")


@app.get("/health", summary="Liveness — is the process up at all")
def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


@app.get("/ready", summary="Readiness — can this instance actually serve traffic")
def ready() -> JSONResponse:
    """Phase 20 spec §78-80 — distinct from `/health`: a process can be
    alive (liveness) while its database/Redis connection is down
    (not ready) — a load balancer/orchestrator should stop routing traffic
    here without restarting the process, which `/health` alone can't
    signal. Each check is independently best-effort (mirrors
    `SystemHealthService`'s existing pattern) so one down dependency is
    reported precisely, not just a blanket failure."""
    checks: dict[str, str] = {}
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001 - reported as a component status, not raised
        checks["database"] = "down"
    finally:
        db.close()

    try:
        redis_client.ping()
        checks["redis"] = "ok"
    except Exception:  # noqa: BLE001
        checks["redis"] = "down"

    ready_status = all(v == "ok" for v in checks.values())
    return JSONResponse(
        status_code=200 if ready_status else 503,
        content={"ready": ready_status, "checks": checks},
    )
