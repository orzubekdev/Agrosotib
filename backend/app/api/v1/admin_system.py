"""System monitoring + failed job management (Phase 11 spec §40-43)."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.core.exceptions import BackgroundJobNotFoundError
from app.core.job_tracking import retry_job_by_name
from app.core.redis import get_redis
from app.models.enums import BackgroundJobStatus
from app.models.user import User
from app.repositories.background_job_repository import BackgroundJobRepository
from app.schemas.pagination import Page
from app.schemas.system import BackgroundJobRead, SystemHealthRead
from app.services.system_health_service import SystemHealthService

router = APIRouter(prefix="/admin/system", tags=["admin"])

_require_read = require_permission("system.read")
_require_manage = require_permission("system.manage")


def get_system_health_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> SystemHealthService:
    return SystemHealthService(db, redis_client)


@router.get("", response_model=SystemHealthRead, summary="System health overview")
def system_health(
    _admin: User = Depends(_require_read),
    service: SystemHealthService = Depends(get_system_health_service),
) -> SystemHealthRead:
    return service.health()


@router.get("/jobs", response_model=Page[BackgroundJobRead], summary="Background job run history")
def list_jobs(
    status: BackgroundJobStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: SystemHealthService = Depends(get_system_health_service),
) -> Page[BackgroundJobRead]:
    items, total = service.list_jobs(status=status, page=page, page_size=page_size)
    return Page.of(
        [BackgroundJobRead.model_validate(j) for j in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/jobs/{job_id}/retry",
    response_model=BackgroundJobRead,
    summary="Re-enqueue a failed job's underlying Celery task",
    responses={404: {"description": "BACKGROUND_JOB_NOT_FOUND"}},
)
def retry_job(
    job_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> BackgroundJobRead:
    repo = BackgroundJobRepository(db)
    job = repo.get(job_id)
    if job is None:
        raise BackgroundJobNotFoundError("Background job not found")
    retry_job_by_name(job.job_name)
    return BackgroundJobRead.model_validate(job)
