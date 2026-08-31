"""Push-notification device registry (Phase 9 spec §31-33)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.models.user import User
from app.schemas.base import MessageResponse
from app.schemas.device import DeviceRead, DeviceRegisterRequest
from app.services.push_service import PushService

router = APIRouter(prefix="/devices", tags=["devices"])


def get_push_service(db: Session = Depends(get_db)) -> PushService:
    return PushService(db)


@router.post(
    "",
    response_model=DeviceRead,
    status_code=201,
    summary="Register (or re-activate) a push device",
)
def register_device(
    payload: DeviceRegisterRequest,
    user: User = Depends(get_current_active_user),
    service: PushService = Depends(get_push_service),
) -> DeviceRead:
    device = service.register(user.id, device_token=payload.device_token, platform=payload.platform)
    return DeviceRead.model_validate(device)


@router.get("", response_model=list[DeviceRead], summary="List my active devices")
def list_devices(
    user: User = Depends(get_current_active_user),
    service: PushService = Depends(get_push_service),
) -> list[DeviceRead]:
    return [DeviceRead.model_validate(d) for d in service.list_for_user(user.id)]


@router.delete(
    "/{device_id}",
    response_model=MessageResponse,
    summary="Revoke a device (e.g. on logout)",
    responses={404: {"description": "DEVICE_NOT_FOUND"}},
)
def revoke_device(
    device_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: PushService = Depends(get_push_service),
) -> MessageResponse:
    service.revoke(user.id, device_id)
    return MessageResponse(message="Device revoked")
