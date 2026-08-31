import uuid

from sqlalchemy import func, select

from app.models.complaint import Complaint
from app.models.enums import ComplaintStatus
from app.repositories.base import BaseRepository


class ComplaintRepository(BaseRepository[Complaint]):
    model = Complaint

    def list_paginated(
        self,
        *,
        status: ComplaintStatus | None = None,
        against_user_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Complaint], int]:
        base = select(Complaint)
        if status is not None:
            base = base.where(Complaint.status == status)
        if against_user_id is not None:
            base = base.where(Complaint.against_user_id == against_user_id)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Complaint.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total
