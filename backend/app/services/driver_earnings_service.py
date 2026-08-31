"""Driver earnings aggregation (Phase 8 spec §38) — sums the DRIVER_PAYOUT
ledger rows created by DeliveryService.complete() (one per completed
delivery, mirroring how FARMER_PAYOUT is booked in OrderStatusService)."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.driver import DriverProfile
from app.models.enums import TransactionType
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.delivery_repository import DriverAssignmentRepository
from app.repositories.payment_repository import TransactionRepository
from app.schemas.analytics import DriverEarningsPeriodRead
from app.schemas.driver import DriverEarningsRead


def _start_of_day(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class DriverEarningsService:
    def __init__(self, db: Session):
        self.db = db
        self.transactions = TransactionRepository(db)
        self.assignments = DriverAssignmentRepository(db)
        self.analytics_repo = AnalyticsRepository(db)

    def earnings(self, driver: DriverProfile) -> DriverEarningsRead:
        now = datetime.now(UTC)
        today_start = _start_of_day(now)
        week_start = today_start - timedelta(days=now.weekday())
        month_start = today_start.replace(day=1)

        today = self.transactions.sum_by_user_and_type(
            driver.user_id, type=TransactionType.DRIVER_PAYOUT, since=today_start
        )
        weekly = self.transactions.sum_by_user_and_type(
            driver.user_id, type=TransactionType.DRIVER_PAYOUT, since=week_start
        )
        monthly = self.transactions.sum_by_user_and_type(
            driver.user_id, type=TransactionType.DRIVER_PAYOUT, since=month_start
        )
        total = self.transactions.sum_by_user_and_type(
            driver.user_id, type=TransactionType.DRIVER_PAYOUT
        )

        return DriverEarningsRead(
            today_earnings=float(today),
            weekly_earnings=float(weekly),
            monthly_earnings=float(monthly),
            total_earnings=float(total),
            completed_deliveries=self.assignments.count_completed_by_driver(driver.id),
        )

    def today_earnings(self, driver: DriverProfile) -> float:
        today_start = _start_of_day(datetime.now(UTC))
        return float(
            self.transactions.sum_by_user_and_type(
                driver.user_id, type=TransactionType.DRIVER_PAYOUT, since=today_start
            )
        )

    def earnings_by_period(self, driver: DriverProfile) -> DriverEarningsPeriodRead:
        """Phase 15 spec §16 — today/week/month/year/all-time, from the
        Phase 10 ledger (`FinancialTransaction`), not the legacy
        `transactions` table `earnings()`/`today_earnings()` above still
        read. Deliberately a second, additive code path rather than
        rewriting those in place: they back the existing, already-tested
        driver dashboard, and this phase's own critical test (§103 —
        "Earnings: ledger bilan bir xil") only requires *this* number to
        match the ledger, not that the legacy dashboard figure be replaced.
        """
        today = date.today()
        year_start = today.replace(month=1, day=1)
        month_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())
        far_past = date(2000, 1, 1)

        def _sum(d_from: date) -> float:
            return float(self.analytics_repo.sum_driver_earnings(driver.id, d_from, today))

        return DriverEarningsPeriodRead(
            today=_sum(today),
            week=_sum(week_start),
            month=_sum(month_start),
            year=_sum(year_start),
            all_time=_sum(far_past),
        )
