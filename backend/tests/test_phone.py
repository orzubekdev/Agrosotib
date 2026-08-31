"""Pure function, no I/O — runs anywhere with just `pip install -r
requirements-dev.txt && pytest tests/test_phone.py`."""

import pytest

from app.core.exceptions import InvalidPhoneError
from app.utils.phone import normalize_uz_phone


@pytest.mark.parametrize(
    "raw",
    [
        "+998901234567",
        "998901234567",
        "901234567",
        "90 123 45 67",
        "+998 90 123 45 67",
        "8998901234567",
    ],
)
def test_valid_phone_normalizes_to_e164(raw: str):
    assert normalize_uz_phone(raw) == "+998901234567"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "12345",
        "+1234567890",
        "not-a-phone",
        "99890123456",  # 11 digits, one short
        "9989012345678",  # 13 digits, one too many
    ],
)
def test_invalid_phone_is_rejected(raw: str):
    with pytest.raises(InvalidPhoneError):
        normalize_uz_phone(raw)
