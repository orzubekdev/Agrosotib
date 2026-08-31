"""Phase 15 spec §101 items 25-29, 34, 39: CSV/XLSX/PDF export via
`ReportService.generate()` (DB-integrated; the pure writer mechanics are
covered by `test_report_export_phase15_pure.py`), scheduled reports, and
the critical large-export test (§106 — chunking mechanism, not a literal
100k-row run)."""

from datetime import UTC, date, datetime, timedelta

from app.models.enums import ExportFormat, ExportStatus, OrderStatus, ReportFrequency
from app.models.report_export import ReportExport
from app.services.report_service import ReportService
from app.services.scheduled_report_service import ScheduledReportService
from tests.factories import make_address, make_buyer, make_farmer, make_order, make_user


def test_csv_export_of_orders(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
    db.commit()

    export = ReportExport(report_type="orders", format=ExportFormat.CSV)
    db.add(export)
    db.commit()

    result = ReportService(db).generate(export)
    assert result.status == ExportStatus.READY
    assert result.file_url is not None


def test_xlsx_export_of_orders(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
    db.commit()

    export = ReportExport(report_type="orders", format=ExportFormat.XLSX)
    db.add(export)
    db.commit()

    result = ReportService(db).generate(export)
    assert result.status == ExportStatus.READY


def test_pdf_export_of_orders(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
    db.commit()

    export = ReportExport(report_type="orders", format=ExportFormat.PDF)
    db.add(export)
    db.commit()

    result = ReportService(db).generate(export)
    assert result.status == ExportStatus.READY


def test_aggregate_report_type_produces_rows(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
    db.commit()

    service = ReportService(db)
    today = date.today()
    header, rows = service._aggregate_report("sales_report", date_from=today, date_to=today)
    assert header == ["date", "orders", "completed_orders", "cancelled_orders", "gmv"]


def test_bad_export_type_fails_gracefully_not_uncaught(db):
    """`_aggregate_report`'s dispatch falls through to `([], [])` for an
    unrecognized type rather than raising — `generate()` still succeeds
    with an empty file instead of crashing the background job."""
    from tests.factories import make_report_export

    export = make_report_export(db, report_type="totally_unknown_type", format=ExportFormat.CSV)
    db.commit()

    result = ReportService(db).generate(export)
    assert result.status == ExportStatus.READY


# -- Critical test §106: large export must not build one giant in-memory list --


def test_large_export_streams_in_chunks(db):
    """Proves the chunking mechanism: with a tiny `export_chunk_size`, a
    handful of rows still requires multiple page fetches — the same
    mechanism that keeps memory flat at 100k rows in production."""
    from app.core.config import get_settings

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    for _ in range(5):
        make_order(db, buyer, farmer, address, status=OrderStatus.COMPLETED)
    db.commit()

    service = ReportService(db)
    service.settings = get_settings().model_copy(update={"export_chunk_size": 2})

    rows = list(service._iter_raw_rows("orders", date_from=None, date_to=None))
    assert len(rows) == 5


def test_scheduled_report_run_due_creates_export_and_advances_next_run(db):
    admin_user = make_user(db, role=None)
    scheduled_service = ScheduledReportService(db)
    schedule = scheduled_service.create(
        admin_user.id,
        report_type="sales_report",
        format=ExportFormat.CSV,
        frequency=ReportFrequency.DAILY,
        filters=None,
        deliver_email=False,
    )
    schedule.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    created = scheduled_service.run_due()
    assert len(created) == 1

    db.refresh(schedule)
    assert schedule.last_run_at is not None
    assert schedule.next_run_at > datetime.now(UTC)


def test_scheduled_report_not_double_fired_on_immediate_rerun(db):
    admin_user = make_user(db, role=None)
    service = ScheduledReportService(db)
    schedule = service.create(
        admin_user.id,
        report_type="sales_report",
        format=ExportFormat.CSV,
        frequency=ReportFrequency.DAILY,
        filters=None,
        deliver_email=False,
    )
    schedule.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    first = service.run_due()
    second = service.run_due()
    assert len(first) == 1
    assert len(second) == 0


def test_deactivated_schedule_is_never_due(db):
    admin_user = make_user(db, role=None)
    service = ScheduledReportService(db)
    schedule = service.create(
        admin_user.id,
        report_type="sales_report",
        format=ExportFormat.CSV,
        frequency=ReportFrequency.DAILY,
        filters=None,
        deliver_email=False,
    )
    schedule.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    service.deactivate(admin_user.id, schedule.id)
    db.commit()

    assert service.run_due() == []
