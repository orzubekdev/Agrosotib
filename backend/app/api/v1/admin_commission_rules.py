"""Admin CRUD for commission rules (Phase 18 spec §38, Phase 19 spec
§37 — the admin surface Phase 18 never built; see `commission_rule_admin_
service.py`'s docstring)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.commission_rule import (
    CommissionRuleCreate,
    CommissionRuleRead,
    CommissionRuleUpdate,
)
from app.services.commission_rule_admin_service import CommissionRuleAdminService

router = APIRouter(prefix="/admin/commission-rules", tags=["admin"])

_require_manage = require_permission("commission_rules.manage")


def get_service(db: Session = Depends(get_db)) -> CommissionRuleAdminService:
    return CommissionRuleAdminService(db)


@router.get("", response_model=list[CommissionRuleRead], summary="List commission rules")
def list_rules(
    _admin: User = Depends(_require_manage),
    service: CommissionRuleAdminService = Depends(get_service),
) -> list[CommissionRuleRead]:
    return [CommissionRuleRead.model_validate(r) for r in service.list_all()]


@router.post("", response_model=CommissionRuleRead, status_code=201, summary="Create a rule")
def create_rule(
    payload: CommissionRuleCreate,
    _admin: User = Depends(_require_manage),
    service: CommissionRuleAdminService = Depends(get_service),
) -> CommissionRuleRead:
    return CommissionRuleRead.model_validate(service.create(payload))


@router.patch(
    "/{rule_id}",
    response_model=CommissionRuleRead,
    summary="Update a rule",
    responses={404: {"description": "COMMISSION_RULE_NOT_FOUND"}},
)
def update_rule(
    rule_id: uuid.UUID,
    payload: CommissionRuleUpdate,
    _admin: User = Depends(_require_manage),
    service: CommissionRuleAdminService = Depends(get_service),
) -> CommissionRuleRead:
    return CommissionRuleRead.model_validate(service.update(rule_id, payload))


@router.delete(
    "/{rule_id}",
    status_code=204,
    summary="Delete a rule",
    responses={404: {"description": "COMMISSION_RULE_NOT_FOUND"}},
)
def delete_rule(
    rule_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    service: CommissionRuleAdminService = Depends(get_service),
) -> None:
    service.delete(rule_id)
