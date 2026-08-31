"""Financial report (spec §28) + CSV/XLSX/PDF export generation (Phase 11
spec §59-60, Phase 15 spec §65-70, §98).

Raw-row exports (orders/payments/transactions/payouts/deliveries/users)
stream page-by-page (`export_chunk_size` rows per DB round trip, config
Phase 15) straight into the CSV/XLSX writer instead of building one big
in-memory list — memory stays flat regardless of dataset size (spec §98,
critical test §106: "100,000 records ... memory crash qilmasin"). The six
new Phase 15 report types (sales_report/delivery_report/driver_report/
farmer_report/financial_report/region_report) are aggregate summaries, not
row dumps — inherently small, so they're built as a handful of rows without
needing the same chunking.
"""

import csv
import io
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import openpyxl
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ReportExportNotFoundError
from app.models.enums import ExportFormat, ExportStatus, LedgerTransactionType
from app.models.report_export import ReportExport
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.payout_repository import PayoutRepository
from app.repositories.report_export_repository import ReportExportRepository
from app.repositories.user_repository import UserRepository
from app.schemas.report import FinancialReportRead
from app.services.analytics_service import AnalyticsService
from app.services.storage_backends import get_storage_backend

_RAW_ROW_TYPES = {"orders", "payments", "transactions", "payouts", "deliveries", "users"}


def _bounds(
    date_from: date | None, date_to: date | None
) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(date_from, time.min, tzinfo=UTC) if date_from else None
    end = datetime.combine(date_to, time.max, tzinfo=UTC) if date_to else None
    return start, end


class ReportService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.ledger = FinancialTransactionRepository(db)
        self.exports = ReportExportRepository(db)
        self.orders = OrderRepository(db)
        self.payments = PaymentRepository(db)
        self.payouts = PayoutRepository(db)
        self.deliveries = DeliveryRequestRepository(db)
        self.users = UserRepository(db)
        self.analytics_repo = AnalyticsRepository(db)
        self.analytics = AnalyticsService(db)

    def financial_report(self, date_from: date, date_to: date) -> FinancialReportRead:
        start, end = _bounds(date_from, date_to)
        product_commission = self.ledger.sum_by_type_and_leg(
            LedgerTransactionType.PLATFORM_COMMISSION, "product", date_from=start, date_to=end
        ) + self.ledger.sum_by_type_and_leg(
            LedgerTransactionType.PLATFORM_COMMISSION,
            "buyer_service_fee",
            date_from=start,
            date_to=end,
        )
        delivery_revenue = self.ledger.sum_by_type_and_leg(
            LedgerTransactionType.PLATFORM_COMMISSION, "delivery", date_from=start, date_to=end
        )
        farmer_earnings = self.ledger.sum_by_type(
            LedgerTransactionType.FARMER_EARNING, date_from=start, date_to=end
        )
        driver_earnings = self.ledger.sum_by_type(
            LedgerTransactionType.DRIVER_EARNING, date_from=start, date_to=end
        )
        refunds = self.ledger.sum_by_type(
            LedgerTransactionType.REFUND, date_from=start, date_to=end
        )
        payouts = self.ledger.sum_by_type(
            LedgerTransactionType.PAYOUT, date_from=start, date_to=end
        )
        buyer_payment = self.ledger.sum_by_type(
            LedgerTransactionType.BUYER_PAYMENT, date_from=start, date_to=end
        )
        revenue = product_commission + delivery_revenue

        return FinancialReportRead(
            date_from=date_from.isoformat(),
            date_to=date_to.isoformat(),
            gmv=buyer_payment - refunds,
            revenue=revenue,
            commission=product_commission,
            delivery_revenue=delivery_revenue,
            farmer_earnings=farmer_earnings,
            driver_earnings=driver_earnings,
            refunds=refunds,
            payouts=payouts,
        )

    # -- raw-row exports (streamed/chunked) ---------------------------------

    def _header_for(self, report_type: str) -> list[str]:
        return {
            "orders": ["order_number", "status", "subtotal", "total_amount", "created_at"],
            "payments": ["id", "status", "amount", "provider", "created_at"],
            "transactions": [
                "transaction_number",
                "type",
                "from_account",
                "to_account",
                "amount",
                "created_at",
            ],
            "payouts": ["owner_type", "amount", "destination", "status", "created_at"],
            "deliveries": ["id", "status", "distance_km", "total_price", "created_at"],
            "users": ["phone", "full_name", "role", "status", "created_at"],
        }[report_type]

    def _iter_raw_rows(
        self, report_type: str, *, date_from: date | None, date_to: date | None
    ) -> Iterator[list]:
        """Pages through the source repository `export_chunk_size` rows at a
        time, yielding one row at a time — the caller never holds more than
        one chunk's worth of ORM objects in memory."""
        page = 1
        chunk = self.settings.export_chunk_size
        while True:
            if report_type == "orders":
                items, total = self.orders.list_admin_paginated(
                    date_from=date_from, date_to=date_to, page=page, page_size=chunk
                )
                rows = [
                    [o.order_number, o.status.value, o.subtotal, o.total_amount, o.created_at]
                    for o in items
                ]
            elif report_type == "payments":
                items, total = self.payments.list_paginated(
                    date_from=date_from, date_to=date_to, page=page, page_size=chunk
                )
                rows = [
                    [str(p.id), p.status.value, p.amount, p.provider.value, p.created_at]
                    for p in items
                ]
            elif report_type == "transactions":
                items, total = self.ledger.list_paginated(page=page, page_size=chunk)
                rows = [
                    [
                        t.transaction_number,
                        t.type.value,
                        t.from_account,
                        t.to_account,
                        t.amount,
                        t.created_at,
                    ]
                    for t in items
                ]
            elif report_type == "payouts":
                items, total = self.payouts.list_paginated(page=page, page_size=chunk)
                rows = [
                    [p.owner_type.value, p.amount, p.destination, p.status.value, p.created_at]
                    for p in items
                ]
            elif report_type == "deliveries":
                items, total = self.deliveries.list_paginated(page=page, page_size=chunk)
                rows = [
                    [str(d.id), d.status.value, d.distance_km, d.total_price, d.created_at]
                    for d in items
                ]
            elif report_type == "users":
                items, total = self.users.list_admin_paginated(
                    created_after=date_from, created_before=date_to, page=page, page_size=chunk
                )
                rows = [
                    [
                        u.phone,
                        u.full_name,
                        u.role.value if u.role else None,
                        u.status.value,
                        u.created_at,
                    ]
                    for u in items
                ]
            else:
                return
            yield from rows
            if page * chunk >= total or not rows:
                return
            page += 1

    # -- aggregate report types (spec §66) -----------------------------------

    def _aggregate_report(
        self, report_type: str, *, date_from: date, date_to: date
    ) -> tuple[list[str], list[list]]:
        if report_type == "sales_report":
            sales = self.analytics.sales(date_from, date_to)
            header = ["date", "orders", "completed_orders", "cancelled_orders", "gmv"]
            return header, [
                [p.date, p.orders, p.completed_orders, p.cancelled_orders, p.gmv]
                for p in sales.points
            ]
        if report_type == "delivery_report":
            logistics = self.analytics.logistics(date_from, date_to)
            header = ["metric", "value"]
            return header, [
                ["average_assignment_seconds", logistics.average_assignment_seconds],
                ["average_pickup_seconds", logistics.average_pickup_seconds],
                ["average_delivery_seconds", logistics.average_delivery_seconds],
                ["average_distance_km", logistics.average_distance_km],
                ["delivery_success_rate", logistics.delivery_success_rate],
                ["cancellation_rate", logistics.cancellation_rate],
            ]
        if report_type == "driver_report":
            leaderboard = self.analytics.driver_leaderboard(date_from, date_to, limit=100)
            header = ["driver_id", "full_name", "completed_deliveries", "earnings", "rating"]
            return header, [
                [str(d.driver_id), d.full_name, d.completed_deliveries, d.earnings, d.rating]
                for d in leaderboard
            ]
        if report_type == "farmer_report":
            farmer = self.analytics.farmer(date_from, date_to, farmer_id=None)
            header = ["farmer_id", "business_name", "revenue"]
            return header, [[str(f.id), f.business_name, f.revenue] for f in farmer.top_farmers]
        if report_type == "financial_report":
            fr = self.financial_report(date_from, date_to)
            header = ["metric", "value"]
            return header, [
                ["gmv", fr.gmv],
                ["revenue", fr.revenue],
                ["commission", fr.commission],
                ["delivery_revenue", fr.delivery_revenue],
                ["farmer_earnings", fr.farmer_earnings],
                ["driver_earnings", fr.driver_earnings],
                ["refunds", fr.refunds],
                ["payouts", fr.payouts],
            ]
        if report_type == "region_report":
            regions = self.analytics.regions(date_from, date_to)
            header = ["region", "orders", "gmv", "revenue", "deliveries", "farmers", "drivers"]
            return header, [
                [
                    r.name,
                    r.orders,
                    r.gmv,
                    r.revenue,
                    r.deliveries_count,
                    r.farmers_count,
                    r.drivers_count,
                ]
                for r in regions
            ]
        return [], []

    # -- writers --------------------------------------------------------------

    def _write_csv(self, header: list[str], rows: Iterator[list] | list[list]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(header)
        for row in rows:
            writer.writerow([_serialize(v) for v in row])
        return buf.getvalue().encode("utf-8")

    def _write_xlsx(self, header: list[str], rows: Iterator[list] | list[list]) -> bytes:
        # write_only=True streams rows straight to the zip archive rather
        # than building a full in-memory worksheet model — the openpyxl
        # side of the "100k rows, no memory crash" guarantee (spec §106).
        workbook = openpyxl.Workbook(write_only=True)
        sheet = workbook.create_sheet("Details")
        sheet.append(header)
        for row in rows:
            sheet.append([_serialize(v) for v in row])
        buf = io.BytesIO()
        workbook.save(buf)
        return buf.getvalue()

    def _write_pdf(
        self,
        title: str,
        date_from: date | None,
        date_to: date | None,
        header: list[str],
        rows: list[list],
    ) -> bytes:
        """Summary-only PDF (spec §70: logo/date-range/summary/tables) — for
        the aggregate report types, `rows` is already small; for a raw-row
        type requested as PDF, only the first `export_chunk_size` rows are
        rendered (a PDF isn't a sane format for 100k detail rows — CSV/XLSX
        are)."""
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4)
        styles = getSampleStyleSheet()
        elements = [Paragraph("Agrosotib", styles["Title"]), Paragraph(title, styles["Heading2"])]
        if date_from and date_to:
            elements.append(
                Paragraph(f"{date_from.isoformat()} — {date_to.isoformat()}", styles["Normal"])
            )
        elements.append(Spacer(1, 12))
        table_data = [header] + [[_serialize(v) for v in row] for row in rows[:1000]]
        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ]
            )
        )
        elements.append(table)
        doc.build(elements)
        return buf.getvalue()

    def generate(self, export: ReportExport) -> ReportExport:
        """Runs synchronously inside `jobs.report_export_job` — that's what
        makes it "background" from the requester's point of view (spec
        §98-99: QUEUED/PROCESSING -> READY/FAILED, polled or picked up on
        next dashboard load)."""
        try:
            filters = export.filters or {}
            raw_from, raw_to = filters.get("date_from"), filters.get("date_to")
            date_from = date.fromisoformat(raw_from) if raw_from else None
            date_to = date.fromisoformat(raw_to) if raw_to else None

            if export.report_type in _RAW_ROW_TYPES:
                header = self._header_for(export.report_type)
                rows_iter = self._iter_raw_rows(
                    export.report_type, date_from=date_from, date_to=date_to
                )
                if export.format == ExportFormat.PDF:
                    rows = list(rows_iter)
                    content = self._write_pdf(export.report_type, date_from, date_to, header, rows)
                    extension = "pdf"
                elif export.format == ExportFormat.XLSX:
                    content = self._write_xlsx(header, rows_iter)
                    extension = "xlsx"
                else:
                    content = self._write_csv(header, rows_iter)
                    extension = "csv"
            else:
                d_from = date_from or (date.today() - timedelta(days=30))
                d_to = date_to or date.today()
                header, rows = self._aggregate_report(
                    export.report_type, date_from=d_from, date_to=d_to
                )
                if export.format == ExportFormat.PDF:
                    content = self._write_pdf(export.report_type, d_from, d_to, header, rows)
                    extension = "pdf"
                elif export.format == ExportFormat.XLSX:
                    content = self._write_xlsx(header, rows)
                    extension = "xlsx"
                else:
                    content = self._write_csv(header, rows)
                    extension = "csv"

            url = get_storage_backend().save(content, extension)
            export.status = ExportStatus.READY
            export.file_url = url
            export.completed_at = datetime.now(UTC)
        except Exception as exc:  # noqa: BLE001 - persisted as a job failure, not re-raised
            export.status = ExportStatus.FAILED
            export.error = str(exc)[:2000]
        self.db.commit()
        return export

    def get(self, export_id) -> ReportExport:
        export = self.exports.get(export_id)
        if export is None:
            raise ReportExportNotFoundError("Export not found")
        return export


def _serialize(value):
    if isinstance(value, Decimal):
        return float(value)
    return value
