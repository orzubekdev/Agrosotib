import uuid

from pydantic import BaseModel, Field

from app.models.enums import DeliveryMethod


class CheckoutRequest(BaseModel):
    """`address_id` is the buyer's own delivery address — required for
    FARMER_DELIVERY/AGROSOTIB_DRIVER (nothing to deliver to otherwise),
    optional for PICKUP (the buyer goes to the farmer, spec §4/§9)."""

    address_id: uuid.UUID | None = None
    delivery_method: DeliveryMethod
    notes: str | None = Field(None, max_length=1000)
