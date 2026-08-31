"""Phase 19 critical-scenario tests — DB required (Postgres), not executable
in this sandbox (see repo verification notes). Covers the genuinely new
Phase 19 paths: fraud/risk scoring (user + order), product moderation
required-reason enforcement, document approve/reject, buyer verification,
admin MFA enroll/confirm/disable, GDPR data export/deletion, A/B
experiment assignment persistence, and the admin escrow/commission-rule
admin surface Phase 18 never exposed.
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import (
    DataRequestAlreadyPendingError,
    DocumentAlreadyReviewedError,
    InvalidMfaCodeError,
    MfaAlreadyEnabledError,
    RejectionReasonRequiredError,
)
from app.core.totp import current_code
from app.models.enums import (
    DataRequestStatus,
    DocumentStatus,
    EscrowStatus,
    PaymentStatus,
    ProductModerationStatus,
    ProductRejectionReason,
    RecipientType,
    RiskEntityType,
    RiskLevel,
    UserRole,
    VerificationStatus,
)
from app.models.escrow import Escrow
from app.repositories.escrow_repository import EscrowRepository
from app.schemas.buyer import BuyerVerificationUpdate
from app.schemas.commission_rule import CommissionRuleCreate
from app.schemas.product import ProductModerationUpdate
from app.services.admin_mfa_service import AdminMfaService
from app.services.buyer_service import BuyerService
from app.services.commission_rule_admin_service import CommissionRuleAdminService
from app.services.data_request_service import DataRequestService
from app.services.experiment_service import ExperimentService
from app.services.farmer_document_service import FarmerDocumentService
from app.services.product_service import ProductService
from app.services.risk_scoring_service import RiskScoringService
from tests.factories import (
    make_address,
    make_admin_user,
    make_buyer,
    make_farmer,
    make_farmer_document,
    make_order,
    make_payment,
    make_payment_attempt,
    make_product,
    make_user,
)


def test_risk_scoring_flags_a_burst_of_failed_payments(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db, buyer.user)
    order = make_order(db, buyer, farmer, address)
    payment = make_payment(db, order, status=PaymentStatus.FAILED)
    for _ in range(5):
        make_payment_attempt(db, payment, status=PaymentStatus.FAILED, created_at=datetime.now(UTC))

    score = RiskScoringService(db).score_user(buyer.user_id)

    assert score.signals.get("failed_payments_burst") == 30
    assert score.score >= 30
    assert score.level in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL)


def test_risk_scoring_order_flags_new_account_high_value(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db, buyer.user)
    order = make_order(
        db, buyer, farmer, address, subtotal=Decimal("3000000"), total_amount=Decimal("3000000")
    )

    score = RiskScoringService(db).score_order(order.id)

    assert score.entity_type == RiskEntityType.ORDER
    assert score.signals.get("new_account_high_value") == 25


def test_product_moderation_requires_reason_for_rejection(db):
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    service = ProductService(db)

    with pytest.raises(RejectionReasonRequiredError):
        service.admin_moderate(
            product.id, ProductModerationUpdate(status=ProductModerationStatus.REJECTED)
        )

    moderated = service.admin_moderate(
        product.id,
        ProductModerationUpdate(
            status=ProductModerationStatus.REJECTED,
            rejection_reason=ProductRejectionReason.PROHIBITED_PRODUCT,
        ),
    )
    assert moderated.moderation_status == ProductModerationStatus.REJECTED


def test_document_review_is_idempotent_guarded(db):
    farmer = make_farmer(db)
    document = make_farmer_document(db, farmer)
    service = FarmerDocumentService(db)

    reviewed = service.admin_review(document.id, status=DocumentStatus.APPROVED)
    assert reviewed.status == DocumentStatus.APPROVED

    with pytest.raises(DocumentAlreadyReviewedError):
        service.admin_review(document.id, status=DocumentStatus.REJECTED)


def test_buyer_verification_updates_status(db):
    buyer = make_buyer(db)
    admin_user = make_admin_user(db)
    service = BuyerService(db)

    assert buyer.verification_status == VerificationStatus.PENDING
    updated = service.admin_set_verification(
        admin_user.user,
        buyer.id,
        BuyerVerificationUpdate(status=VerificationStatus.APPROVED, note="Docs checked"),
    )
    assert updated.verification_status == VerificationStatus.APPROVED


def test_admin_mfa_enroll_confirm_disable_round_trip(db):
    admin_user = make_admin_user(db)
    service = AdminMfaService(db)

    secret, uri = service.enroll(admin_user)
    assert secret in uri
    assert admin_user.two_factor_enabled is False

    with pytest.raises(InvalidMfaCodeError):
        service.confirm(admin_user, "000000")

    service.confirm(admin_user, current_code(secret))
    assert admin_user.two_factor_enabled is True

    with pytest.raises(MfaAlreadyEnabledError):
        service.enroll(admin_user)

    service.disable(admin_user, current_code(secret))
    assert admin_user.two_factor_enabled is False
    assert admin_user.two_factor_secret_encrypted is None


def test_data_export_is_synchronous_and_completed(db):
    user = make_user(db, UserRole.BUYER)
    service = DataRequestService(db)

    request = service.request_export(user)

    assert request.status == DataRequestStatus.COMPLETED
    assert request.export_file_path is not None


def test_second_pending_deletion_request_is_rejected(db):
    user = make_user(db, UserRole.BUYER)
    service = DataRequestService(db)

    service.request_deletion(user)
    with pytest.raises(DataRequestAlreadyPendingError):
        service.request_deletion(user)


def test_data_deletion_admin_approval_deactivates_account(db):
    user = make_user(db, UserRole.BUYER)
    admin_user = make_admin_user(db)
    service = DataRequestService(db)

    request = service.request_deletion(user)
    processed = service.admin_process_deletion(
        request.id, admin_user_id=admin_user.id, approve=True, note="Verified"
    )

    assert processed.status == DataRequestStatus.COMPLETED
    db.refresh(user)
    assert user.is_active is False


def test_experiment_assignment_is_stable_across_calls(db):
    user = make_user(db, UserRole.BUYER)
    service = ExperimentService(db)
    service.create("checkout_ui", "Checkout UI test", [("A", 1), ("B", 1)])

    first = service.variant_for("checkout_ui", user.id)
    second = service.variant_for("checkout_ui", user.id)

    assert first in ("A", "B")
    assert first == second


def test_admin_commission_rule_crud(db):
    service = CommissionRuleAdminService(db)
    rule = service.create(
        CommissionRuleCreate(seller_type=RecipientType.FARMER, percentage=0.08, enabled=True)
    )
    assert rule.percentage == Decimal("0.08")

    all_rules = service.list_all()
    assert any(r.id == rule.id for r in all_rules)

    service.delete(rule.id)
    assert service.list_all() == [] or all(r.id != rule.id for r in service.list_all())


def test_admin_escrow_repository_lists_escrows(db):
    """Sanity check that escrows are visible to the admin escrow
    repository — the visibility gap Phase 18 left and this phase closed
    (Phase 18 built the model/service but exposed no admin endpoint)."""
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db, buyer.user)
    order = make_order(db, buyer, farmer, address)
    payment = make_payment(db, order, status=PaymentStatus.PAID)
    escrow = Escrow(
        order_id=order.id,
        payment_id=payment.id,
        amount=order.total_amount,
        status=EscrowStatus.HELD,
    )
    db.add(escrow)
    db.flush()

    items, total = EscrowRepository(db).list_paginated(status=None, page=1, page_size=20)
    assert total >= 1
    assert any(e.id == escrow.id for e in items)
