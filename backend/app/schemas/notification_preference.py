from pydantic import BaseModel

from app.schemas.base import ORMBase


class NotificationPreferenceRead(ORMBase):
    in_app: bool
    push: bool
    sms: bool
    email: bool
    telegram: bool


class NotificationPreferenceUpdate(BaseModel):
    """All optional — PUT applies only the fields the client actually sent,
    so a partial update (e.g. only flipping `sms`) can't accidentally reset
    the other channels to their schema defaults."""

    in_app: bool | None = None
    push: bool | None = None
    sms: bool | None = None
    email: bool | None = None
    telegram: bool | None = None
