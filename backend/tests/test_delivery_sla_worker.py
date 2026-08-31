"""`workers/delivery_sla_worker.py` — thin wrapper, tested at the module
boundary (Phase 9 spec §50-51, test #27). DB required."""

from datetime import UTC, datetime, timedelta

from app.models.enums import DeliveryRequestStatus
from app.workers.delivery_sla_worker import run_sla_check
from tests.factories import make_address, make_buyer, make_delivery_request, make_farmer, make_order


def test_run_sla_check_returns_breached_deliveries(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    delivery_request.updated_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()

    breached = run_sla_check(db)

    assert delivery_request.id in {d.id for d in breached}
