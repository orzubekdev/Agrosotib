import uuid
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Generic CRUD used by every domain repository. Keeps SQLAlchemy query
    construction out of the service layer (docs/architecture.md §2:
    api -> services -> repositories -> models)."""

    model: type[ModelType]

    def __init__(self, db: Session):
        self.db = db

    def get(self, id: uuid.UUID) -> ModelType | None:
        return self.db.get(self.model, id)

    def list(self, *, limit: int = 50, offset: int = 0) -> list[ModelType]:
        stmt = select(self.model).limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def create(self, obj: ModelType) -> ModelType:
        self.db.add(obj)
        self.db.flush()
        return obj

    def update(self, obj: ModelType, **fields) -> ModelType:
        for key, value in fields.items():
            setattr(obj, key, value)
        self.db.flush()
        return obj

    def delete(self, obj: ModelType) -> None:
        self.db.delete(obj)
        self.db.flush()
