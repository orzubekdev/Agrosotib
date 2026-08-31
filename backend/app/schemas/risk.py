import uuid
from datetime import datetime

from app.models.enums import RiskEntityType, RiskLevel
from app.schemas.base import ORMBase


class RiskScoreRead(ORMBase):
    id: uuid.UUID
    entity_type: RiskEntityType
    entity_id: uuid.UUID
    score: int
    level: RiskLevel
    signals: dict[str, int]
    computed_at: datetime
