from sqlalchemy import func, select

from app.models.background_job import BackgroundJob
from app.models.enums import BackgroundJobStatus
from app.repositories.base import BaseRepository


class BackgroundJobRepository(BaseRepository[BackgroundJob]):
    model = BackgroundJob

    def list_paginated(
        self, *, status: BackgroundJobStatus | None = None, page: int, page_size: int
    ) -> tuple[list[BackgroundJob], int]:
        base = select(BackgroundJob)
        if status is not None:
            base = base.where(BackgroundJob.status == status)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(BackgroundJob.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_failed(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(BackgroundJob)
                .where(BackgroundJob.status == BackgroundJobStatus.FAILED)
            )
            or 0
        )

    def count_pending(self) -> int:
        """Phase 19 spec §88 — queue-depth proxy: jobs enqueued/running but
        not yet finished. No real message-broker queue-length metric is
        exposed by this codebase's Celery setup, so this table (written by
        `track_job()` around every job run) is the closest available
        signal."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(BackgroundJob)
                .where(
                    BackgroundJob.status.in_(
                        (BackgroundJobStatus.PENDING, BackgroundJobStatus.RUNNING)
                    )
                )
            )
            or 0
        )
