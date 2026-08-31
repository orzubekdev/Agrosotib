import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin
from app.models.enums import RiskEntityType, RiskLevel


class RiskScore(UUIDMixin, Base):
    """Spec §67-73 — fraud/risk scoring, rule-based MVP (spec §72 says so
    explicitly; a future ML classifier would replace `signals`'s rule
    contributions with model output, not the table shape). One row per
    (entity_type, entity_id), recomputed in place by `RiskScoringService`
    on demand — not a running background classifier, since there's no
    training data or model to run continuously yet.

    `signals` is a JSONB map of `{rule_name: points_contributed}` (spec
    §73's examples: "5 failed payments / 10 min -> +30") — kept alongside
    the total `score` so an admin reviewing `/admin/risk/users` can see
    *why* a score is what it is, not just the number.
    """

    __tablename__ = "risk_scores"
    __table_args__ = (UniqueConstraint("entity_type", "entity_id", name="uq_risk_scores_entity"),)

    entity_type: Mapped[RiskEntityType] = mapped_column(
        Enum(RiskEntityType, name="risk_entity_type"), nullable=False, index=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    # Indexed per spec §142's explicit `risk_scores(score)` ask, on top of
    # the `level` index above (level is the coarser, more common filter;
    # score supports range/sort queries the band alone can't).
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    level: Mapped[RiskLevel] = mapped_column(
        Enum(RiskLevel, name="risk_level"), nullable=False, default=RiskLevel.LOW, index=True
    )
    signals: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
