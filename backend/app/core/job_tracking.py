"""`@track_job("jobs.some_task")` — wraps a Celery task function to record
one `BackgroundJob` row per invocation (Phase 11 spec §42, §74). Uses its
own DB session, independent of whatever session the task body itself opens
(and closes) internally, so a failure inside the task doesn't also corrupt
the tracking write. Exceptions are recorded then re-raised — Celery's own
retry/error visibility is unaffected, this is additive bookkeeping only.
"""

import functools
from collections.abc import Callable
from datetime import UTC, datetime

from app.core.database import SessionLocal
from app.models.background_job import BackgroundJob
from app.models.enums import BackgroundJobStatus


def track_job(job_name: str) -> Callable:
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            tracking_db = SessionLocal()
            job = BackgroundJob(job_name=job_name, status=BackgroundJobStatus.RUNNING)
            tracking_db.add(job)
            tracking_db.commit()
            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                job.status = BackgroundJobStatus.FAILED
                job.error = str(exc)[:2000]
                job.finished_at = datetime.now(UTC)
                tracking_db.commit()
                tracking_db.close()
                raise
            job.status = BackgroundJobStatus.SUCCESS
            job.finished_at = datetime.now(UTC)
            tracking_db.commit()
            tracking_db.close()
            return result

        return wrapper

    return decorator


def retry_job_by_name(job_name: str) -> None:
    """Admin "retry" action (spec §42) — re-enqueues the named Celery task.
    Every job this project defines takes no arguments (see `app/jobs/
    tasks.py`), so a bare `send_task` is enough; a future task with required
    args would need this extended, not the callers of it."""
    from app.core.celery_app import celery_app

    celery_app.send_task(job_name)
