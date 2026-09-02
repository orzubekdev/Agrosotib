"""require_active_buyer() branching — exercised directly with a stand-in
BuyerProfile, no FastAPI request cycle or DB needed (mirrors
tests/test_require_approved_seller.py from Phase 4)."""

from types import SimpleNamespace

import pytest

from app.core.dependencies import require_active_buyer
from app.core.exceptions import BuyerSuspendedError
from app.models.enums import BuyerStatus


def _buyer(status: BuyerStatus):
    return SimpleNamespace(status=status)


def test_active_buyer_passes():
    buyer = _buyer(BuyerStatus.ACTIVE)
    assert require_active_buyer(buyer) is buyer


def test_suspended_buyer_is_blocked():
    buyer = _buyer(BuyerStatus.SUSPENDED)
    with pytest.raises(BuyerSuspendedError):
        require_active_buyer(buyer)
