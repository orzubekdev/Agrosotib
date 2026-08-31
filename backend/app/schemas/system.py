import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import BackgroundJobStatus
from app.schemas.base import ORMBase


class ComponentHealth(BaseModel):
    name: str
    status: str  # "ok" | "degraded" | "down"
    detail: str | None = None


class SystemHealthRead(BaseModel):
    """Spec §40-41, extended Phase 19 spec §87-88 with `queue_depth`
    (pending/running background jobs + pending outbox events — the closest
    available proxy in this codebase to a real broker queue-length metric).
    API latency, 5xx error rate, and CPU/RAM/DB-connection-pool metrics are
    **not** included — those need a real APM/metrics-collection layer
    (Prometheus, a request-timing middleware with a time-series store) that
    doesn't exist in this project and can't be meaningfully simulated in a
    dev sandbox with no live traffic; documented as a deferred gap rather
    than faked with placeholder numbers."""

    components: list[ComponentHealth]
    websocket_connections: int
    failed_jobs: int
    failed_events: int
    queue_depth: int


class BackgroundJobRead(ORMBase):
    id: uuid.UUID
    job_name: str
    status: BackgroundJobStatus
    attempts: int
    error: str | None
    created_at: datetime
    last_retry_at: datetime | None
    finished_at: datetime | None
