import uuid
from datetime import datetime

from app.schemas.base import ORMBase


class AuditLogRead(ORMBase):
    id: uuid.UUID
    admin_id: uuid.UUID | None
    performed_by_user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    old_value: dict | None
    new_value: dict | None
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
