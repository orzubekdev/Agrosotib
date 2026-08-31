"""Admin TOTP/MFA (Phase 19 spec §108-109) — the real implementation behind
`AdminUser.two_factor_enabled`, which existed as a schema stub with no
enrollment/verification logic behind it (confirmed by the Phase 19 survey).
`app/core/totp.py` (hand-rolled RFC 6238, no new dependency) generates and
checks codes; `app/core/crypto.py` (Fernet, keyed off `jwt_secret_key`)
encrypts the secret at rest — the one credential-adjacent value this table
holds.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.exceptions import (
    InvalidMfaCodeError,
    MfaAlreadyEnabledError,
    MfaNotEnabledError,
    MfaNotPendingError,
)
from app.core.totp import generate_secret, provisioning_uri, verify_code
from app.models.admin_rbac import AdminUser
from app.repositories.admin_rbac_repository import AdminUserRepository


class AdminMfaService:
    def __init__(self, db: Session):
        self.db = db
        self.admin_users = AdminUserRepository(db)

    def enroll(self, admin_user: AdminUser) -> tuple[str, str]:
        """Returns (secret, otpauth_uri). Stores the secret encrypted but
        leaves `two_factor_enabled` False until `confirm()` proves the
        admin can actually generate a valid code with it — otherwise a
        typo'd QR scan would permanently lock the account out."""
        if admin_user.two_factor_enabled:
            raise MfaAlreadyEnabledError("MFA is already enabled for this account")
        secret = generate_secret()
        admin_user.two_factor_secret_encrypted = encrypt_secret(secret)
        self.db.commit()
        return secret, provisioning_uri(secret, account=admin_user.email)

    def confirm(self, admin_user: AdminUser, code: str) -> None:
        if admin_user.two_factor_enabled:
            raise MfaAlreadyEnabledError("MFA is already enabled for this account")
        if admin_user.two_factor_secret_encrypted is None:
            raise MfaNotPendingError("Call enroll() first")
        secret = decrypt_secret(admin_user.two_factor_secret_encrypted)
        if not verify_code(secret, code):
            raise InvalidMfaCodeError("Invalid or expired code")
        admin_user.two_factor_enabled = True
        self.db.commit()

    def disable(self, admin_user: AdminUser, code: str) -> None:
        if not admin_user.two_factor_enabled or admin_user.two_factor_secret_encrypted is None:
            raise MfaNotEnabledError("MFA is not enabled for this account")
        secret = decrypt_secret(admin_user.two_factor_secret_encrypted)
        if not verify_code(secret, code):
            raise InvalidMfaCodeError("Invalid or expired code")
        admin_user.two_factor_enabled = False
        admin_user.two_factor_secret_encrypted = None
        self.db.commit()

    def verify_login_code(self, admin_user_id: uuid.UUID, code: str) -> bool:
        admin_user = self.admin_users.get(admin_user_id)
        if admin_user is None or not admin_user.two_factor_enabled:
            return False
        if admin_user.two_factor_secret_encrypted is None:
            return False
        secret = decrypt_secret(admin_user.two_factor_secret_encrypted)
        return verify_code(secret, code)
