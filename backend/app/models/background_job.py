from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import BackgroundJobStatus


class BackgroundJob(UUIDMixin, TimestampMixin, Base):
    """One row per Celery task invocation this project chooses to track
    (spec §42, §74) — a lightweight, generic run-log, not a full task queue
    (Celery/Redis already is one). Written by `app.core.job_tracking.
    track_job()`, a decorator wrapping each periodic task; `GET
    /admin/system/jobs` reads it, and a `FAILED` row's job_name can be
    re-invoked via `POST /admin/system/jobs/{id}/retry`. Distinct from
    `outbox_events`/`OutboxEvent` (Phase 9's own per-event delivery
    tracking, still the source of truth for "Failed Events" — spec
    explicitly separates the two concepts in §42 vs §43)."""

    __tablename__ = "background_jobs"

    job_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status: Mapped[BackgroundJobStatus] = mapped_column(
        Enum(BackgroundJobStatus, name="background_job_status"),
        nullable=False,
        default=BackgroundJobStatus.PENDING,
        index=True,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    last_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
