import uuid
from datetime import datetime

from app.schemas.base import ORMBase


class InvoiceRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    invoice_number: str
    subtotal: float
    tax_rate: float
    tax_amount: float
    total_amount: float
    issued_at: datetime
