"""Admin panel authentication — a separate login flow from the marketplace's
phone+OTP `users` table (spec §1). Email + password, its own JWT token type
(`TokenType.ADMIN_ACCESS`/`ADMIN_REFRESH`), its own refresh-token table
(`AdminRefreshToken`), and brute-force protection (spec §66): a fixed-window
rate limit per IP+email (`RateLimitService`, reused from OTP/location) plus
a failed-attempt lockout counter on the account itself.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AdminAccountBlockedError,
    AdminAccountLockedError,
    AdminAuthError,
    AdminLoginRateLimitError,
    InvalidMfaCodeError,
    InvalidRefreshTokenError,
    MfaCodeRequiredError,
    PasswordResetRateLimitError,
)
from app.core.passwords import hash_password, validate_password_strength, verify_password
from app.core.security import (
    TokenType,
    create_admin_access_token,
    create_admin_refresh_token,
    decode_token,
)
from app.models.admin_rbac import AdminRefreshToken, AdminUser
from app.models.audit_log import AuditLog
from app.models.enums import AdminUserStatus, EmailTokenPurpose
from app.repositories.admin_rbac_repository import AdminRefreshTokenRepository, AdminUserRepository
from app.services.admin_mfa_service import AdminMfaService
from app.services.email_token_service import EmailTokenService
from app.services.rate_limit_service import RateLimitService

logger = logging.getLogger("agrosotib.auth")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class AdminTokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


class AdminAuthService:
    def __init__(self, db: Session, redis_client: redis.Redis):
        self.db = db
        self.redis = redis_client
        self.settings = get_settings()
        self.admin_users = AdminUserRepository(db)
        self.tokens = AdminRefreshTokenRepository(db)
        self.email_tokens = EmailTokenService(db)
        self.mfa = AdminMfaService(db)

    def login(
        self,
        email: str,
        password: str,
        *,
        ip: str | None,
        device_info: str | None,
        mfa_code: str | None = None,
    ) -> tuple[AdminTokenPair, AdminUser]:
        rate_key = f"admin_login_rl:{(ip or 'unknown')}:{email.lower()}"
        if not RateLimitService(self.redis).hit(
            rate_key, limit=self.settings.admin_login_rate_limit_per_minute, window_seconds=60
        ):
            raise AdminLoginRateLimitError("Too many login attempts — try again shortly")

        admin_user = self.admin_users.get_by_email(email)
        if admin_user is None:
            # Same generic error as a wrong password — no email-existence
            # oracle.
            raise AdminAuthError("Invalid email or password")

        if admin_user.status == AdminUserStatus.BLOCKED:
            raise AdminAccountBlockedError("This admin account is blocked")

        now = datetime.now(UTC)
        if admin_user.locked_until is not None and admin_user.locked_until > now:
            raise AdminAccountLockedError("Account temporarily locked — try again later")

        if not verify_password(password, admin_user.password_hash):
            admin_user.failed_login_attempts += 1
            if admin_user.failed_login_attempts >= self.settings.admin_login_max_failed_attempts:
                admin_user.locked_until = now + timedelta(
                    seconds=self.settings.admin_login_lockout_seconds
                )
            self.db.commit()
            raise AdminAuthError("Invalid email or password")

        # Spec §108-109 — a second factor, checked only after the password
        # already passed (never leaks whether 2FA is on to a wrong-password
        # attempt). `mfa_code=None` here means "haven't asked for it yet,"
        # not "user has no 2FA" — the client re-submits login with the code
        # once it sees MFA_CODE_REQUIRED, same request shape both times.
        if admin_user.two_factor_enabled:
            if mfa_code is None:
                raise MfaCodeRequiredError("This account requires a 2FA code")
            if not self.mfa.verify_login_code(admin_user.id, mfa_code):
                raise InvalidMfaCodeError("Invalid or expired 2FA code")

        admin_user.failed_login_attempts = 0
        admin_user.locked_until = None
        # Spec §110 — a login from an IP that doesn't match the account's
        # last known one is flagged for later admin review (not blocked —
        # blocking on IP alone would lock out traveling/roaming admins).
        if admin_user.last_login_ip is not None and admin_user.last_login_ip != ip:
            self.db.add(
                AuditLog(
                    admin_id=admin_user.id,
                    action="ADMIN_LOGIN_NEW_IP",
                    entity_type="admin_user",
                    entity_id=admin_user.id,
                    old_value={"ip": admin_user.last_login_ip},
                    new_value={"ip": ip},
                    ip_address=ip,
                )
            )
        admin_user.last_login_at = now
        admin_user.last_login_ip = ip
        self.db.commit()

        pair = self._issue_pair(admin_user, device_info=device_info, ip_address=ip)
        return pair, admin_user

    def refresh(
        self, raw_refresh_token: str, *, ip: str | None, device_info: str | None
    ) -> tuple[AdminTokenPair, AdminUser]:
        decode_token(raw_refresh_token, expected_type=TokenType.ADMIN_REFRESH)

        existing = self.tokens.get_valid_by_hash(_hash_token(raw_refresh_token))
        if existing is None:
            raise InvalidRefreshTokenError("Refresh token is invalid, expired, or already used")

        admin_user = self.admin_users.get_with_role(existing.admin_user_id)
        if admin_user is None or admin_user.status == AdminUserStatus.BLOCKED:
            raise InvalidRefreshTokenError("Admin account no longer exists or is blocked")

        self.tokens.revoke(existing)
        pair = self._issue_pair(admin_user, device_info=device_info, ip_address=ip)
        return pair, admin_user

    def logout(self, raw_refresh_token: str) -> None:
        existing = self.tokens.get_by_hash(_hash_token(raw_refresh_token))
        if existing is not None and existing.revoked_at is None:
            self.tokens.revoke(existing)

    def logout_all(self, admin_user_id: uuid.UUID) -> int:
        return self.tokens.revoke_all_for_admin_user(admin_user_id)

    def request_password_reset(self, email: str, ip: str | None) -> None:
        """Always succeeds from the caller's point of view, regardless of
        whether the email matches an account — same no-oracle principle
        `login()` already applies to wrong-password vs. unknown-email
        (spec §74)."""
        rate_key = f"password_reset_rl:{(ip or 'unknown')}:{email.lower()}"
        if not RateLimitService(self.redis).hit(
            rate_key, limit=self.settings.password_reset_rate_limit_per_hour, window_seconds=3600
        ):
            raise PasswordResetRateLimitError("Too many reset requests — try again later")

        admin_user = self.admin_users.get_by_email(email)
        if admin_user is None:
            return
        token = self.email_tokens.issue(
            EmailTokenPurpose.PASSWORD_RESET, admin_user_id=admin_user.id
        )
        # MVP: MockEmailProvider-equivalent — logs what would be sent
        # rather than calling a real email gateway (spec §36 DON'T DO).
        logger.info("PASSWORD_RESET_EMAIL to=%s token=%s (mock)", email, token)

    def reset_password(self, raw_token: str, new_password: str) -> None:
        validate_password_strength(new_password)
        entry = self.email_tokens.consume(EmailTokenPurpose.PASSWORD_RESET, raw_token)
        admin_user = self.admin_users.get(entry.admin_user_id)
        if admin_user is None:
            raise AdminAuthError("This account no longer exists")
        admin_user.password_hash = hash_password(new_password)
        admin_user.failed_login_attempts = 0
        admin_user.locked_until = None
        self.db.commit()
        # Every existing session is revoked — a password reset is exactly
        # the "assume the account may have been compromised" case
        # (docs/business-logic.md precedent: logout-all already exists for
        # the user-initiated equivalent).
        self.tokens.revoke_all_for_admin_user(admin_user.id)
        logger.info("ADMIN_PASSWORD_RESET admin_user_id=%s", admin_user.id)

    def _issue_pair(
        self, admin_user: AdminUser, *, device_info: str | None, ip_address: str | None
    ) -> AdminTokenPair:
        role_name = admin_user.admin_role.name.value
        access = create_admin_access_token(admin_user.id, role_name)
        refresh = create_admin_refresh_token(admin_user.id, role_name)

        self.tokens.create(
            AdminRefreshToken(
                admin_user_id=admin_user.id,
                token_hash=_hash_token(refresh.token),
                jti=refresh.jti,
                expires_at=refresh.expires_at,
                device_info=device_info,
                ip_address=ip_address,
            )
        )
        self.db.commit()

        return AdminTokenPair(
            access_token=access.token,
            refresh_token=refresh.token,
            expires_in=int((access.expires_at - datetime.now(UTC)).total_seconds()),
        )
