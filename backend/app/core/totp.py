"""RFC 6238 TOTP — hand-rolled with stdlib `hmac`/`hashlib`/`base64` instead
of adding the `pyotp` dependency (spec §108's admin MFA needs one function
to generate a secret, one to render a `otpauth://` URI for a QR code, and
one to verify a 6-digit code — not worth a new package for that surface).
Standard parameters: SHA-1, 6 digits, 30-second step (what every
authenticator app — Google/Microsoft/Authy — assumes by default).
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

_DIGITS = 6
_STEP_SECONDS = 30
_LOOK_AROUND_STEPS = 1  # accept the previous/next 30s window for clock skew


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("utf-8").rstrip("=")


def _hotp(secret_b32: str, counter: int) -> str:
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**_DIGITS)
    return str(code).zfill(_DIGITS)


def current_code(secret_b32: str, *, at: float | None = None) -> str:
    counter = int((at if at is not None else time.time()) // _STEP_SECONDS)
    return _hotp(secret_b32, counter)


def verify_code(secret_b32: str, code: str, *, at: float | None = None) -> bool:
    now = at if at is not None else time.time()
    counter = int(now // _STEP_SECONDS)
    code = code.strip()
    return any(
        hmac.compare_digest(_hotp(secret_b32, counter + delta), code)
        for delta in range(-_LOOK_AROUND_STEPS, _LOOK_AROUND_STEPS + 1)
    )


def provisioning_uri(secret_b32: str, *, account: str, issuer: str = "Agrosotib Admin") -> str:
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret_b32}"
        f"&issuer={quote(issuer)}&digits={_DIGITS}&period={_STEP_SECONDS}"
    )
