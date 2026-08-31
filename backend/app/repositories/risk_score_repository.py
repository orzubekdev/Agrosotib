import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.enums import RiskEntityType, RiskLevel
from app.models.risk_score import RiskScore
from app.repositories.base import BaseRepository


class RiskScoreRepository(BaseRepository[RiskScore]):
    model = RiskScore

    def get_for_entity(self, entity_type: RiskEntityType, entity_id: uuid.UUID) -> RiskScore | None:
        return self.db.scalars(
            select(RiskScore).where(
                RiskScore.entity_type == entity_type, RiskScore.entity_id == entity_id
            )
        ).first()

    def upsert(
        self,
        entity_type: RiskEntityType,
        entity_id: uuid.UUID,
        *,
        score: int,
        level: RiskLevel,
        signals: dict,
        computed_at: datetime,
    ) -> RiskScore:
        existing = self.get_for_entity(entity_type, entity_id)
        if existing is None:
            existing = RiskScore(
                entity_type=entity_type,
                entity_id=entity_id,
                score=score,
                level=level,
                signals=signals,
                computed_at=computed_at,
            )
            self.db.add(existing)
        else:
            existing.score = score
            existing.level = level
            existing.signals = signals
            existing.computed_at = computed_at
        self.db.flush()
        return existing

    def list_paginated(
        self,
        *,
        entity_type: RiskEntityType,
        level: RiskLevel | None = None,
        min_score: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[RiskScore], int]:
        base = select(RiskScore).where(RiskScore.entity_type == entity_type)
        if level is not None:
            base = base.where(RiskScore.level == level)
        if min_score is not None:
            base = base.where(RiskScore.score >= min_score)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(RiskScore.score.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_by_level_since(self, level: RiskLevel, *, since: datetime) -> int:
        """Feeds the `fraud_spike` alert metric — how many entities crossed
        into `level` (or above, since scores are recomputed in place and
        this counts current rows, not historical transitions) since a
        cutoff, keyed off `computed_at`."""
        return (
            self.db.scalar(
                select(func.count()).where(RiskScore.level == level, RiskScore.computed_at >= since)
            )
            or 0
        )
