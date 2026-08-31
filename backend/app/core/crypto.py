"""Symmetric encryption for the one field that needs it at rest: an admin's
TOTP secret (Phase 19 spec §108). `cryptography` is already an installed
transitive dependency of `python-jose[cryptography]` — no new package
needed. The Fernet key is derived from `jwt_secret_key` (SHA-256, base64url-
encoded to Fernet's required 32 raw bytes) rather than a separate secret, so
there's one fewer value to provision/rotate; changing `jwt_secret_key`
invalidates every stored TOTP secret exactly the same way it already
invalidates every issued JWT, which is an acceptable, already-existing
blast radius for this project's threat model.
"""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    digest = hashlib.sha256(get_settings().jwt_secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
