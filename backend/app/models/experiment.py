import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ExperimentStatus


class Experiment(UUIDMixin, TimestampMixin, Base):
    """Spec §102-103 — A/B testing architecture only (same "ships as CRUD,
    no engine wired to real traffic yet" scoping as Phase 17's
    RecurringOrder): `ExperimentAssignmentService.variant_for()` exists and
    is deterministic/stable per user, but no endpoint in this codebase
    currently branches its behavior on an assignment — a future checkout-
    UI-A/B (spec §103's own example) would call `variant_for()` at the
    point it needs to diverge. Building that without a second real UI to
    diverge into would be dead code with nothing to control.
    """

    __tablename__ = "experiments"

    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[ExperimentStatus] = mapped_column(
        Enum(ExperimentStatus, name="experiment_status"),
        nullable=False,
        default=ExperimentStatus.DRAFT,
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    variants: Mapped[list["ExperimentVariant"]] = relationship(
        back_populates="experiment", cascade="all, delete-orphan", passive_deletes=True
    )


class ExperimentVariant(UUIDMixin, Base):
    """`weight` is a relative allocation weight (not necessarily summing to
    100) — `ExperimentAssignmentService` normalizes across an experiment's
    variants at assignment time."""

    __tablename__ = "experiment_variants"
    __table_args__ = (
        UniqueConstraint("experiment_id", "key", name="uq_experiment_variants_key"),
        CheckConstraint("weight > 0", name="experiment_variant_weight_positive"),
    )

    experiment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(50), nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    experiment: Mapped["Experiment"] = relationship(back_populates="variants")


class ExperimentAssignment(UUIDMixin, Base):
    """One row per (experiment, user) — assignment is computed once and
    kept stable for that user for the experiment's lifetime.
    `converted_at` is set by whatever call site defines "conversion" for
    that experiment (e.g. a completed checkout) — left null otherwise."""

    __tablename__ = "experiment_assignments"
    __table_args__ = (
        UniqueConstraint("experiment_id", "user_id", name="uq_experiment_assignments_user"),
    )

    experiment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    variant_key: Mapped[str] = mapped_column(String(50), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
