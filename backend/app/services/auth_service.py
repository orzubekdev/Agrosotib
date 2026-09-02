"""Orchestrates the phone+OTP auth flow: send/verify OTP, create-or-fetch the
user, issue/rotate/revoke tokens, and role selection + profile creation.
Thin on purpose — the actual OTP and JWT mechanics live in OtpService /
TokenService; this class just sequences them and talks to the DB."""

import logging
import uuid
from dataclasses import dataclass

import redis
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AccountDisabledError,
    DuplicateEmailError,
    DuplicatePhoneError,
    InvalidEmailTokenError,
    InvalidRoleError,
    SessionNotFoundError,
)
from app.models.buyer import BuyerProfile
from app.models.driver import DriverProfile
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    EmailTokenPurpose,
    Language,
    NotificationType,
    OtpUseCase,
    UserRole,
)
from app.models.farmer import SellerProfile
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.auth_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import SelectRoleRequest
from app.services.analytics_event_service import AnalyticsEventService
from app.services.email_token_service import EmailTokenService
from app.services.notification_service import NotificationService
from app.services.otp_service import OtpService
from app.services.token_service import TokenPair, TokenService
from app.utils.phone import normalize_uz_phone

logger = logging.getLogger("agrosotib.auth")


@dataclass
class VerifyOtpResult:
    tokens: TokenPair
    user: User
    is_new_user: bool


class AuthService:
    def __init__(self, db: Session, redis_client: redis.Redis):
        self.db = db
        self.otp_service = OtpService(redis_client)
        self.token_service = TokenService(db)
        self.user_repo = UserRepository(db)
        self.refresh_tokens = RefreshTokenRepository(db)
        self.notifications = NotificationService(db)
        self.email_tokens = EmailTokenService(db)
        self.analytics = AnalyticsEventService(db)

    def send_otp(self, raw_phone: str, ip: str | None) -> None:
        phone = normalize_uz_phone(raw_phone)
        self.otp_service.send(phone, ip)

    def verify_otp(
        self, raw_phone: str, code: str, *, device_info: str | None, ip: str | None
    ) -> VerifyOtpResult:
        phone = normalize_uz_phone(raw_phone)
        self.otp_service.verify(phone, code)

        user = self.user_repo.get_by_phone(phone)
        is_new_user = user is None
        if user is None:
            user = self.user_repo.create(User(phone=phone, is_verified=True))
            logger.info("LOGIN_SUCCESS phone=%s new_user=true", phone)
            self.analytics.track(
                AnalyticsEventType.USER_REGISTERED,
                actor_type=AnalyticsActorType.SYSTEM,
                entity_type=AnalyticsEntityType.USER,
                user_id=user.id,
                entity_id=user.id,
            )
        else:
            if not user.is_active:
                logger.info("LOGIN_FAILED phone=%s reason=account_disabled", phone)
                raise AccountDisabledError("Account is disabled")
            if not user.is_verified:
                user.is_verified = True
            logger.info("LOGIN_SUCCESS phone=%s new_user=false", phone)

        # New-device login alert (Phase 14 spec §75-76) — only for a
        # returning user; a brand-new account's very first session isn't a
        # meaningful "is this really you" signal.
        if not is_new_user and self._is_new_device(user.id, device_info):
            self.notifications.create(
                user.id,
                NotificationType.SECURITY_ALERT,
                "Yangi qurilmadan kirish",
                "Hisobingizga yangi qurilmadan kirildi. Bu siz emassiz deb hisoblasangiz, "
                "barcha seanslarni tugating.",
            )

        self.analytics.track(
            AnalyticsEventType.USER_LOGIN,
            actor_type=AnalyticsActorType.SYSTEM,
            entity_type=AnalyticsEntityType.USER,
            user_id=user.id,
            entity_id=user.id,
        )
        tokens = self.token_service.issue_pair(user, device_info=device_info, ip_address=ip)
        self.db.commit()
        return VerifyOtpResult(tokens=tokens, user=user, is_new_user=is_new_user)

    def _is_new_device(self, user_id: uuid.UUID, device_info: str | None) -> bool:
        if not device_info:
            return False
        existing = self.refresh_tokens.list_active_for_user(user_id)
        return not any(t.device_info == device_info for t in existing)

    def refresh(
        self, raw_refresh_token: str, *, device_info: str | None, ip: str | None
    ) -> tuple[TokenPair, User]:
        pair, user = self.token_service.rotate(
            raw_refresh_token, device_info=device_info, ip_address=ip
        )
        self.db.commit()
        logger.info("TOKEN_REFRESHED user_id=%s", user.id)
        return pair, user

    def logout(self, raw_refresh_token: str) -> None:
        self.token_service.revoke(raw_refresh_token)
        self.db.commit()
        logger.info("LOGOUT")

    def logout_all(self, user_id: uuid.UUID) -> int:
        count = self.token_service.revoke_all_for_user(user_id)
        self.db.commit()
        logger.info("LOGOUT_ALL user_id=%s revoked=%d", user_id, count)
        return count

    def list_sessions(self, user_id: uuid.UUID) -> list[RefreshToken]:
        return self.refresh_tokens.list_active_for_user(user_id)

    def revoke_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        session = self.refresh_tokens.get_owned(session_id, user_id)
        if session is None:
            raise SessionNotFoundError("Session not found")
        self.refresh_tokens.revoke(session)
        self.db.commit()
        logger.info("SESSION_REVOKED user_id=%s session_id=%s", user_id, session_id)

    def request_phone_change(self, user: User, raw_new_phone: str, ip: str | None) -> None:
        new_phone = normalize_uz_phone(raw_new_phone)
        if self.user_repo.get_by_phone(new_phone) is not None:
            raise DuplicatePhoneError("This phone number is already in use")
        self.otp_service.send(new_phone, ip, use_case=OtpUseCase.PHONE_CHANGE)

    def confirm_phone_change(self, user: User, raw_new_phone: str, code: str) -> User:
        new_phone = normalize_uz_phone(raw_new_phone)
        self.otp_service.verify(new_phone, code, use_case=OtpUseCase.PHONE_CHANGE)
        if self.user_repo.get_by_phone(new_phone) is not None:
            raise DuplicatePhoneError("This phone number is already in use")

        old_phone = user.phone
        user.phone = new_phone
        self.notifications.create(
            user.id,
            NotificationType.SECURITY_ALERT,
            "Telefon raqami o'zgartirildi",
            f"Hisobingiz telefon raqami {old_phone} dan {new_phone} ga o'zgartirildi.",
        )
        self.db.commit()
        logger.info("PHONE_CHANGED user_id=%s", user.id)
        return user

    def update_language(self, user: User, language: Language) -> User:
        user.preferred_language = language
        self.db.commit()
        return user

    def request_email_verification(self, user: User, email: str) -> None:
        if self.user_repo.get_by_email(email) is not None:
            raise DuplicateEmailError("This email is already in use")
        user.email = email
        user.is_email_verified = False
        self.db.commit()
        token = self.email_tokens.issue(EmailTokenPurpose.EMAIL_VERIFICATION, user_id=user.id)
        logger.info("EMAIL_VERIFICATION_SENT user_id=%s token=%s (mock)", user.id, token)

    def confirm_email_verification(self, raw_token: str) -> User:
        entry = self.email_tokens.consume(EmailTokenPurpose.EMAIL_VERIFICATION, raw_token)
        user = self.user_repo.get(entry.user_id)
        if user is None:
            raise InvalidEmailTokenError("This account no longer exists")
        user.is_email_verified = True
        self.db.commit()
        return user

    def select_role(self, user: User, payload: SelectRoleRequest) -> User:
        if user.role is not None:
            raise InvalidRoleError("Role is already set for this account")

        user.role = payload.role
        if payload.full_name:
            user.full_name = payload.full_name

        if payload.role == UserRole.SELLER:
            farmer = SellerProfile(user_id=user.id, business_name=payload.business_name)
            self.db.add(farmer)
            self.db.flush()
            self.analytics.track(
                AnalyticsEventType.FARMER_REGISTERED,
                actor_type=AnalyticsActorType.FARMER,
                entity_type=AnalyticsEntityType.FARMER,
                user_id=user.id,
                entity_id=farmer.id,
            )
        elif payload.role == UserRole.BUYER:
            self.db.add(
                BuyerProfile(
                    user_id=user.id,
                    company_name=payload.company_name,
                    business_type=payload.business_type,
                )
            )
        elif payload.role == UserRole.DRIVER:
            driver = DriverProfile(user_id=user.id, license_number=payload.license_number)
            self.db.add(driver)
            self.db.flush()
            self.analytics.track(
                AnalyticsEventType.DRIVER_REGISTERED,
                actor_type=AnalyticsActorType.DRIVER,
                entity_type=AnalyticsEntityType.DRIVER,
                user_id=user.id,
                entity_id=driver.id,
            )

        self.db.commit()
        logger.info("ROLE_SELECTED user_id=%s role=%s", user.id, payload.role.value)
        return user
