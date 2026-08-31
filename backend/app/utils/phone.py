"""Uzbekistan phone number normalization. Accepts the common input shapes
(90 123 45 67 / +998901234567 / 998901234567) and always returns
+998XXXXXXXXX, or raises InvalidPhoneError for anything else."""

import re

from app.core.exceptions import InvalidPhoneError

_DIGITS_ONLY = re.compile(r"\D+")
_UZ_NATIONAL = re.compile(r"^998\d{9}$")


def normalize_uz_phone(raw: str) -> str:
    if not raw:
        raise InvalidPhoneError("Phone number is required")

    digits = _DIGITS_ONLY.sub("", raw)

    if len(digits) == 9:
        digits = "998" + digits
    elif len(digits) == 12 and digits.startswith("998"):
        pass
    elif len(digits) == 13 and digits.startswith("8998"):
        digits = digits[1:]
    else:
        raise InvalidPhoneError(f"Invalid Uzbek phone number: {raw!r}")

    if not _UZ_NATIONAL.match(digits):
        raise InvalidPhoneError(f"Invalid Uzbek phone number: {raw!r}")

    return f"+{digits}"
