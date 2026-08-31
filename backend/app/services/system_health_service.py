"""System monitoring (Phase 11 spec §40-43). Every live check is best-effort
and defensive — a component being unreachable must show up as "down" in the
response, never raise and 500 the health endpoint itself (the whole point
of a health check is to work when something else is broken).
"""

import redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.core.ws_manager import connection_manager
from app.models.enums import BackgroundJobStatus
from app.repositories.background_job_repository import BackgroundJobRepository
from app.repositories.outbox_repository import OutboxEventRepository
from app.schemas.system import ComponentHealth, SystemHealthRead
from app.services.storage_backends import get_storage_backend


def _check_database(db: Session) -> ComponentHealth:
    try:
        db.execute(text("SELECT 1"))
        return ComponentHealth(name="database", status="ok")
    except Exception as exc:  # noqa: BLE001 - reported as component status, not raised
        return ComponentHealth(name="database", status="down", detail=str(exc)[:200])


def _check_redis(redis_client: redis.Redis) -> ComponentHealth:
    try:
        redis_client.ping()
        return ComponentHealth(name="redis", status="ok")
    except Exception as exc:  # noqa: BLE001
        return ComponentHealth(name="redis", status="down", detail=str(exc)[:200])


def _check_workers() -> ComponentHealth:
    try:
        stats = celery_app.control.inspect(timeout=1.0).stats()
        if stats:
            return ComponentHealth(name="workers", status="ok", detail=f"{len(stats)} worker(s)")
        return ComponentHealth(name="workers", status="down", detail="No workers responded")
    except Exception as exc:  # noqa: BLE001 - no broker reachable in this sandbox, expected
        return ComponentHealth(name="workers", status="down", detail=str(exc)[:200])


def _check_storage() -> ComponentHealth:
    try:
        get_storage_backend()
        return ComponentHealth(name="storage", status="ok")
    except Exception as exc:  # noqa: BLE001
        return ComponentHealth(name="storage", status="down", detail=str(exc)[:200])


class SystemHealthService:
    def __init__(self, db: Session, redis_client: redis.Redis):
        self.db = db
        self.redis = redis_client
        self.jobs = BackgroundJobRepository(db)
        self.outbox = OutboxEventRepository(db)

    def health(self) -> SystemHealthRead:
        components = [
            _check_database(self.db),
            _check_redis(self.redis),
            _check_workers(),
            _check_storage(),
        ]
        return SystemHealthRead(
            components=components,
            websocket_connections=connection_manager.total_connections(),
            failed_jobs=self.jobs.count_failed(),
            failed_events=self.outbox.count_failed(),
            queue_depth=self.jobs.count_pending() + self.outbox.count_pending(),
        )

    def list_jobs(self, *, status: BackgroundJobStatus | None, page: int, page_size: int):
        return self.jobs.list_paginated(status=status, page=page, page_size=page_size)
