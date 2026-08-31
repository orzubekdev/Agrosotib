"""Platform settings + feature flags (Phase 11 spec §54-58). Critical
settings (commission/payout/payment) are audited on every change (spec
§55)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import AdminPrincipal, require_admin_principal
from app.core.request_utils import client_ip
from app.schemas.settings import (
    FeatureFlagRead,
    FeatureFlagUpdate,
    PlatformSettingRead,
    PlatformSettingUpdate,
)
from app.services.audit_service import AuditService
from app.services.settings_service import CRITICAL_SETTING_KEYS, SettingsService

router = APIRouter(prefix="/admin/settings", tags=["admin"])

_require_manage = require_admin_principal("settings.manage")
_require_flags = require_admin_principal("feature_flags.manage")


def get_settings_service(db: Session = Depends(get_db)) -> SettingsService:
    return SettingsService(db)


@router.get("", response_model=list[PlatformSettingRead], summary="List platform settings")
def list_settings(
    _principal: AdminPrincipal = Depends(_require_manage),
    service: SettingsService = Depends(get_settings_service),
) -> list[PlatformSettingRead]:
    return service.list_settings()


@router.patch(
    "/{key}",
    response_model=PlatformSettingRead,
    summary="Update a platform setting",
    responses={
        400: {"description": "INVALID_SETTING_VALUE"},
        404: {"description": "SETTING_NOT_FOUND"},
    },
)
def update_setting(
    key: str,
    payload: PlatformSettingUpdate,
    request: Request,
    principal: AdminPrincipal = Depends(_require_manage),
    service: SettingsService = Depends(get_settings_service),
    db: Session = Depends(get_db),
) -> PlatformSettingRead:
    before = service.get_setting(key)
    old_value = before.value
    updated_by = principal.admin_user.id if principal.admin_user else None
    setting = service.update_setting(key, payload.value, updated_by=updated_by)

    if key in CRITICAL_SETTING_KEYS:
        AuditService(db).log(
            principal,
            action="SETTINGS_CHANGED",
            entity_type="platform_setting",
            entity_id=None,
            old_value={"key": key, "value": old_value},
            new_value={"key": key, "value": payload.value},
            ip_address=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    return setting


@router.get("/flags", response_model=list[FeatureFlagRead], summary="List feature flags")
def list_flags(
    _principal: AdminPrincipal = Depends(_require_flags),
    service: SettingsService = Depends(get_settings_service),
) -> list[FeatureFlagRead]:
    return service.list_flags()


@router.patch(
    "/flags/{key}",
    response_model=FeatureFlagRead,
    summary="Toggle a feature flag",
    responses={404: {"description": "FEATURE_FLAG_NOT_FOUND"}},
)
def set_flag(
    key: str,
    payload: FeatureFlagUpdate,
    request: Request,
    principal: AdminPrincipal = Depends(_require_flags),
    service: SettingsService = Depends(get_settings_service),
    db: Session = Depends(get_db),
) -> FeatureFlagRead:
    before = service.get_flag(key)
    updated_by = principal.admin_user.id if principal.admin_user else None
    flag = service.set_flag(key, payload.is_enabled, updated_by=updated_by)
    AuditService(db).log(
        principal,
        action="FEATURE_FLAG_TOGGLED",
        entity_type="feature_flag",
        entity_id=None,
        old_value={"key": key, "is_enabled": before.is_enabled},
        new_value={"key": key, "is_enabled": payload.is_enabled},
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return flag
