"""Phase 15 spec §101 items 9-10: driver session tracking + utilization,
and the critical driver test (§103)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.enums import DriverStatus, LedgerTransactionType
from app.schemas.driver import DriverStatusUpdate
from app.services.driver_earnings_service import DriverEarningsService
from app.services.driver_service import DriverService
from app.services.driver_session_service import DriverSessionService
from tests.factories import make_available_driver, make_financial_transaction


def test_going_available_opens_a_session(db):
    driver = make_available_driver(db, status=DriverStatus.OFFLINE)
    DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))

    open_session = DriverSessionService(db).sessions.get_open(driver.id)
    assert open_session is not None
    assert open_session.ended_at is None


def test_going_offline_closes_the_open_session_and_computes_duration(db):
    driver = make_available_driver(db, status=DriverStatus.OFFLINE)
    service = DriverService(db)
    service.set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))

    session = DriverSessionService(db).sessions.get_open(driver.id)
    # Backdate started_at to make the duration assertion meaningful.
    session.started_at = datetime.now(UTC) - timedelta(minutes=30)
    db.flush()

    service.set_status(driver, DriverStatusUpdate(status=DriverStatus.OFFLINE))

    db.refresh(session)
    assert session.ended_at is not None
    assert session.duration_seconds >= 1700  # ~30 minutes, allowing test-run slack


def test_reopening_available_does_not_create_a_second_open_session(db):
    """`DriverSessionService.open()` is idempotent — a driver already
    AVAILABLE somehow re-triggering the transition (shouldn't happen via
    the state machine, but the service itself must not double-open)."""
    driver = make_available_driver(db, status=DriverStatus.OFFLINE)
    sessions = DriverSessionService(db)
    first = sessions.open(driver.id)
    second = sessions.open(driver.id)
    assert first.id == second.id


# -- Critical test §103: driver earnings must match the ledger -------------


def test_driver_earnings_by_period_matches_ledger_sum(db):
    driver = make_available_driver(db)
    make_financial_transaction(
        db,
        type=LedgerTransactionType.DRIVER_EARNING,
        to_account=f"DRIVER:{driver.id}",
        amount=Decimal("15000"),
    )
    make_financial_transaction(
        db,
        type=LedgerTransactionType.DRIVER_EARNING,
        to_account=f"DRIVER:{driver.id}",
        amount=Decimal("25000"),
    )
    db.commit()

    result = DriverEarningsService(db).earnings_by_period(driver)
    assert result.today == 40000.0
    assert result.all_time == 40000.0
