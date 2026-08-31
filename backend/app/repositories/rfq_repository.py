import uuid

from sqlalchemy import func, select

from app.models.enums import QuoteStatus, RfqStatus
from app.models.rfq import Quote, Rfq
from app.repositories.base import BaseRepository


class RfqRepository(BaseRepository[Rfq]):
    model = Rfq

    def list_for_buyer_paginated(
        self, buyer_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[Rfq], int]:
        base = select(Rfq).where(Rfq.buyer_id == buyer_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Rfq.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        )
        return items, total

    def list_open_for_farmer_paginated(
        self, farmer_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[Rfq], int]:
        """Open RFQs for products this farmer actually sells (Phase 17
        spec §84-85) — a farmer only ever sees RFQs relevant to them, not
        every buyer's open request."""
        from app.models.product import Product

        base = (
            select(Rfq)
            .join(Product, Rfq.product_id == Product.id)
            .where(Rfq.status == RfqStatus.OPEN, Product.farmer_id == farmer_id)
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Rfq.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
            )
        )
        return items, total


class QuoteRepository(BaseRepository[Quote]):
    model = Quote

    def list_for_rfq(self, rfq_id: uuid.UUID) -> list[Quote]:
        return list(
            self.db.scalars(select(Quote).where(Quote.rfq_id == rfq_id).order_by(Quote.created_at))
        )

    def list_for_farmer_paginated(
        self, farmer_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[Quote], int]:
        base = select(Quote).where(Quote.farmer_id == farmer_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Quote.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def has_pending_quote(self, rfq_id: uuid.UUID, farmer_id: uuid.UUID) -> bool:
        """A farmer may re-quote after their previous quote was rejected/
        expired/cancelled — only one PENDING quote at a time is blocked."""
        return (
            self.db.scalar(
                select(Quote.id).where(
                    Quote.rfq_id == rfq_id,
                    Quote.farmer_id == farmer_id,
                    Quote.status == QuoteStatus.PENDING,
                )
            )
            is not None
        )
