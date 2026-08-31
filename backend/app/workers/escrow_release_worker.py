"""`jobs.escrow_release` (Phase 18 spec §89) — sweeps every RELEASE_PENDING
escrow whose hold window (`escrow_release_delay_hours`) has elapsed and
moves the farmer's earning from pending to available. A no-op sweep whenever
every order uses the default `escrow_release_delay_hours=0` (nothing is ever
left in RELEASE_PENDING — see `EscrowService.start_release`), so this only
does real work once a deployment configures a positive delay.
"""

from sqlalchemy.orm import Session

from app.services.escrow_service import EscrowService


def run_escrow_release(db: Session, *, batch_size: int = 200) -> int:
    return EscrowService(db).sweep_due_releases(limit=batch_size)
