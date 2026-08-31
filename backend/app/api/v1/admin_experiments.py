"""A/B test experiment admin CRUD (Phase 19 spec §102-103) — architecture
only, see `app/services/experiment_service.py`'s module docstring."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.experiment import ExperimentCreate, ExperimentRead
from app.services.experiment_service import ExperimentService

router = APIRouter(prefix="/admin/experiments", tags=["admin"])

_require_manage = require_permission("experiments.manage")


def get_service(db: Session = Depends(get_db)) -> ExperimentService:
    return ExperimentService(db)


@router.get("", response_model=list[ExperimentRead], summary="List experiments")
def list_experiments(
    _admin: User = Depends(_require_manage),
    service: ExperimentService = Depends(get_service),
) -> list[ExperimentRead]:
    return [ExperimentRead.model_validate(e) for e in service.list_all()]


@router.post("", response_model=ExperimentRead, status_code=201, summary="Create an experiment")
def create_experiment(
    payload: ExperimentCreate,
    _admin: User = Depends(_require_manage),
    service: ExperimentService = Depends(get_service),
) -> ExperimentRead:
    variants = [(v.key, v.weight) for v in payload.variants]
    return ExperimentRead.model_validate(service.create(payload.key, payload.name, variants))


@router.get(
    "/{experiment_id}/conversion",
    response_model=dict[str, dict[str, float | int]],
    summary="Per-variant assigned/converted/conversion_rate",
)
def conversion_report(
    experiment_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    service: ExperimentService = Depends(get_service),
) -> dict[str, dict[str, float | int]]:
    return service.conversion_report(experiment_id)
