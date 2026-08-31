"""require_approved_farmer() branching — exercised directly with a stand-in
FarmerProfile, no FastAPI request cycle or DB needed (mirrors
tests/test_require_role.py from Phase 3)."""

from types import SimpleNamespace

import pytest

from app.core.dependencies import require_approved_farmer
from app.core.exceptions import FarmerNotApprovedError, FarmerSuspendedError
from app.models.enums import FarmerStatus, VerificationStatus


def _farmer(verification_status: VerificationStatus, status: FarmerStatus):
    return SimpleNamespace(verification_status=verification_status, status=status)


def test_approved_active_farmer_passes():
    farmer = _farmer(VerificationStatus.APPROVED, FarmerStatus.ACTIVE)
    assert require_approved_farmer(farmer) is farmer


def test_pending_farmer_is_rejected():
    farmer = _farmer(VerificationStatus.PENDING, FarmerStatus.ACTIVE)
    with pytest.raises(FarmerNotApprovedError):
        require_approved_farmer(farmer)


def test_rejected_farmer_is_rejected():
    farmer = _farmer(VerificationStatus.REJECTED, FarmerStatus.ACTIVE)
    with pytest.raises(FarmerNotApprovedError):
        require_approved_farmer(farmer)


def test_suspended_farmer_is_blocked_even_if_approved():
    farmer = _farmer(VerificationStatus.APPROVED, FarmerStatus.SUSPENDED)
    with pytest.raises(FarmerSuspendedError):
        require_approved_farmer(farmer)


def test_approval_is_checked_before_suspension():
    """A PENDING+SUSPENDED farmer should see FARMER_NOT_APPROVED, not
    FARMER_SUSPENDED — approval is the more fundamental gate."""
    farmer = _farmer(VerificationStatus.PENDING, FarmerStatus.SUSPENDED)
    with pytest.raises(FarmerNotApprovedError):
        require_approved_farmer(farmer)
