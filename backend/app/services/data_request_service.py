"""GDPR-style self-service data export/deletion requests (Phase 19 spec
§106-107) — genuinely new, confirmed absent by the Phase 19 survey.

Export is processed synchronously (spec doesn't demand async, and a single
user's own data is small) and covers the user's core profile plus role-
specific profile fields and an activity summary — not a byte-for-byte dump
of every table this account touches (order line items, chat messages,
etc.), which would be a much larger undertaking than this phase's remaining
scope allows; documented here rather than silently claimed as complete.

Deletion always stays a *request* an admin reviews (`DataRequest.status`
never auto-advances past PENDING from this service) — approving a deletion
deactivates the account (`UserAccountStatus.DEACTIVATED`, reversible) but
does **not** hard-delete or scrub rows, since payments/ledger entries/tax-
relevant history may need to survive under retention rules the requester
can't waive themselves (spec §107's own caveat). A real "erase everything
except what compliance requires" pipeline is a separate, larger feature.
"""

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DataRequestAlreadyPendingError,
    DataRequestAlreadyProcessedError,
    DataRequestNotFoundError,
)
from app.models.buyer import BuyerProfile
from app.models.data_request import DataRequest
from app.models.driver import DriverProfile
from app.models.enums import DataRequestStatus, DataRequestType, UserAccountStatus
from app.models.farmer import SellerProfile
from app.models.order import Order
from app.models.user import User
from app.repositories.data_request_repository import DataRequestRepository
from app.services.storage_backends import get_storage_backend


class DataRequestService:
    def __init__(self, db: Session):
        self.db = db
        self.requests = DataRequestRepository(db)
        self.storage = get_storage_backend()

    def _collect_export_payload(self, user: User) -> dict:
        payload: dict = {
            "user": {
                "id": str(user.id),
                "phone": user.phone,
                "full_name": user.full_name,
                "role": user.role.value if user.role else None,
                "created_at": user.created_at.isoformat(),
            }
        }
        buyer = self.db.scalars(select(BuyerProfile).where(BuyerProfile.user_id == user.id)).first()
        if buyer is not None:
            order_count = (
                self.db.scalar(select(func.count()).where(Order.buyer_id == buyer.id)) or 0
            )
            payload["buyer_profile"] = {
                "company_name": buyer.company_name,
                "business_type": buyer.business_type.value,
                "rating": float(buyer.rating),
                "total_orders": order_count,
            }
        farmer = self.db.scalars(
            select(SellerProfile).where(SellerProfile.user_id == user.id)
        ).first()
        if farmer is not None:
            payload["farmer_profile"] = {
                "business_name": farmer.business_name,
                "rating": float(farmer.rating),
                "verification_status": farmer.verification_status.value,
            }
        driver = self.db.scalars(
            select(DriverProfile).where(DriverProfile.user_id == user.id)
        ).first()
        if driver is not None:
            payload["driver_profile"] = {
                "rating": float(driver.rating),
                "verification_status": driver.verification_status.value,
            }
        return payload

    def request_export(self, user: User) -> DataRequest:
        if self.requests.has_pending(user.id, DataRequestType.EXPORT):
            raise DataRequestAlreadyPendingError("An export request is already pending")

        payload = self._collect_export_payload(user)
        content = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        file_path = self.storage.save(content, "json")

        request = DataRequest(
            user_id=user.id,
            type=DataRequestType.EXPORT,
            status=DataRequestStatus.COMPLETED,
            export_file_path=file_path,
            processed_at=datetime.now(UTC),
        )
        self.requests.create(request)
        self.db.commit()
        return request

    def request_deletion(self, user: User, *, note: str | None = None) -> DataRequest:
        if self.requests.has_pending(user.id, DataRequestType.DELETION):
            raise DataRequestAlreadyPendingError("A deletion request is already pending")
        request = DataRequest(
            user_id=user.id,
            type=DataRequestType.DELETION,
            status=DataRequestStatus.PENDING,
            note=note,
        )
        self.requests.create(request)
        self.db.commit()
        return request

    def list_for_user(self, user_id: uuid.UUID) -> list[DataRequest]:
        return self.requests.list_for_user(user_id)

    def _get(self, request_id: uuid.UUID) -> DataRequest:
        request = self.requests.get(request_id)
        if request is None:
            raise DataRequestNotFoundError("Data request not found")
        return request

    def admin_process_deletion(
        self, request_id: uuid.UUID, *, admin_user_id: uuid.UUID, approve: bool, note: str | None
    ) -> DataRequest:
        request = self._get(request_id)
        if request.status != DataRequestStatus.PENDING:
            raise DataRequestAlreadyProcessedError(f"Request is already {request.status}")

        if approve:
            user = self.db.get(User, request.user_id)
            if user is not None:
                user.status = UserAccountStatus.DEACTIVATED
                user.is_active = False
            request.status = DataRequestStatus.COMPLETED
        else:
            request.status = DataRequestStatus.REJECTED
        request.note = note or request.note
        request.processed_by_admin_id = admin_user_id
        request.processed_at = datetime.now(UTC)
        self.db.commit()
        return request
