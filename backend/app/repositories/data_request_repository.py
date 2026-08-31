import uuid

from sqlalchemy import func, select

from app.models.data_request import DataRequest
from app.models.enums import DataRequestStatus, DataRequestType
from app.repositories.base import BaseRepository


class DataRequestRepository(BaseRepository[DataRequest]):
    model = DataRequest

    def list_for_user(self, user_id: uuid.UUID) -> list[DataRequest]:
        return list(
            self.db.scalars(
                select(DataRequest)
                .where(DataRequest.user_id == user_id)
                .order_by(DataRequest.created_at.desc())
            )
        )

    def has_pending(self, user_id: uuid.UUID, type: DataRequestType) -> bool:
        return (
            self.db.scalar(
                select(func.count()).where(
                    DataRequest.user_id == user_id,
                    DataRequest.type == type,
                    DataRequest.status == DataRequestStatus.PENDING,
                )
            )
            or 0
        ) > 0

    def list_admin_paginated(
        self,
        *,
        status: DataRequestStatus | None,
        type: DataRequestType | None,
        page: int,
        page_size: int,
    ) -> tuple[list[DataRequest], int]:
        base = select(DataRequest)
        if status is not None:
            base = base.where(DataRequest.status == status)
        if type is not None:
            base = base.where(DataRequest.type == type)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(DataRequest.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total
