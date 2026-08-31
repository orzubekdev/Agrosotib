"""B2B invoice access (Phase 17 spec §100-103) — both the buyer and the
farmer on an order may view/download its invoice; `InvoiceService.
get_for_user` does the ownership check, so this router doesn't need a
role-specific dependency."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import OrderNotFoundError
from app.models.user import User
from app.repositories.order_repository import OrderRepository
from app.schemas.invoice import InvoiceRead
from app.services.invoice_service import InvoiceService

router = APIRouter(prefix="/orders", tags=["invoices"])


def get_invoice_service(db: Session = Depends(get_db)) -> InvoiceService:
    return InvoiceService(db)


def _get_order(db: Session, order_id: uuid.UUID):
    order = OrderRepository(db).get_with_detail(order_id)
    if order is None:
        raise OrderNotFoundError("Order not found")
    return order


@router.get(
    "/{order_id}/invoice",
    response_model=InvoiceRead,
    summary="Invoice for an order",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ORDER_NOT_FOUND"}},
)
def get_invoice(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: InvoiceService = Depends(get_invoice_service),
) -> InvoiceRead:
    order = _get_order(db, order_id)
    invoice = service.get_for_user(user, order)
    return InvoiceRead.model_validate(invoice)


@router.get(
    "/{order_id}/invoice/pdf",
    summary="Invoice PDF download",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ORDER_NOT_FOUND"}},
)
def get_invoice_pdf(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: InvoiceService = Depends(get_invoice_service),
) -> Response:
    order = _get_order(db, order_id)
    invoice = service.get_for_user(user, order)
    pdf_bytes = service.render_pdf(invoice, order)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice.invoice_number}.pdf"'},
    )
