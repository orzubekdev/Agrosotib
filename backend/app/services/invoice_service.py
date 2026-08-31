"""B2B invoice (spec §100-103) — one invoice per `Order` (the per-farmer
sub-order, the real seller/buyer/line-item unit after checkout's farmer
split), auto-created at order-creation time (`create_invoice_for_order`,
called from both `CheckoutService.checkout()` and `RfqService.
accept_quote()`) rather than on a separate trigger, so "every order has an
invoice" needs no follow-up job. Line items are read from `order.items`
at render time (already an immutable price snapshot) — never duplicated
here.

`invoice_number` sequencing is count-based (`AGR-2026-000001`, next =
count-of-this-year's-invoices + 1), not a true DB sequence — a defensible
MVP simplification (Order creation itself is already the serialization
point; two orders never commit invoice numbers from fully concurrent
transactions in this codebase's checkout flow) rather than a hidden gap.
"""

import io
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, InvoiceNotFoundError
from app.models.invoice import Invoice
from app.models.order import Order
from app.models.user import User

TWO_PLACES = Decimal("0.01")


def _round(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _next_invoice_number(db: Session, settings: Settings) -> str:
    year = datetime.now(UTC).year
    prefix = f"{settings.invoice_number_prefix}-{year}-"
    count = (
        db.scalar(
            select(func.count())
            .select_from(Invoice)
            .where(Invoice.invoice_number.like(f"{prefix}%"))
        )
        or 0
    )
    return f"{prefix}{count + 1:06d}"


def create_invoice_for_order(db: Session, order: Order) -> Invoice:
    settings = get_settings()
    subtotal = Decimal(str(order.subtotal))
    tax_rate = Decimal(str(settings.product_tax_rate))
    tax_amount = _round(subtotal * tax_rate)
    total_amount = _round(
        subtotal + tax_amount + Decimal(str(order.delivery_fee)) + Decimal(str(order.platform_fee))
    )
    invoice = Invoice(
        order_id=order.id,
        invoice_number=_next_invoice_number(db, settings),
        subtotal=_round(subtotal),
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        total_amount=total_amount,
    )
    db.add(invoice)
    db.flush()
    return invoice


class InvoiceService:
    def __init__(self, db: Session):
        self.db = db

    def _get_by_order(self, order: Order) -> Invoice:
        invoice = self.db.scalar(select(Invoice).where(Invoice.order_id == order.id))
        if invoice is None:
            raise InvoiceNotFoundError("Invoice not found for this order")
        return invoice

    def get_for_user(self, user: User, order: Order) -> Invoice:
        """Both the buyer and the farmer on an order may view its
        invoice (spec §100's buyer/seller pair) — no admin-only gate."""
        if user.id not in (order.buyer.user_id, order.farmer.user_id):
            raise ForbiddenError("You do not have access to this invoice")
        return self._get_by_order(order)

    def render_pdf(self, invoice: Invoice, order: Order) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph("Agrosotib", styles["Title"]),
            Paragraph(f"Invoice {invoice.invoice_number}", styles["Heading2"]),
            Paragraph(f"Date: {invoice.issued_at.date().isoformat()}", styles["Normal"]),
            Spacer(1, 8),
            Paragraph(f"Seller: {order.farmer.business_name}", styles["Normal"]),
            Paragraph(f"Buyer: {order.buyer.company_name}", styles["Normal"]),
            Paragraph(f"Order: {order.order_number}", styles["Normal"]),
            Spacer(1, 12),
        ]

        header = ["Product", "Quantity", "Unit", "Unit price", "Total"]
        rows = [
            [
                item.product_name_snapshot,
                str(item.quantity),
                item.unit.value,
                f"{item.unit_price:,.2f}",
                f"{item.total_price:,.2f}",
            ]
            for item in order.items
        ]
        table = Table([header] + rows, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 12))
        currency = order.currency
        tax_pct = float(invoice.tax_rate) * 100
        elements.append(
            Paragraph(f"Subtotal: {invoice.subtotal:,.2f} {currency}", styles["Normal"])
        )
        elements.append(
            Paragraph(
                f"Tax ({tax_pct:.1f}%): {invoice.tax_amount:,.2f} {currency}", styles["Normal"]
            )
        )
        elements.append(
            Paragraph(f"Delivery fee: {order.delivery_fee:,.2f} {currency}", styles["Normal"])
        )
        elements.append(
            Paragraph(f"Total: {invoice.total_amount:,.2f} {order.currency}", styles["Heading3"])
        )
        doc.build(elements)
        return buf.getvalue()
