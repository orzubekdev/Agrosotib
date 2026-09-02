import uuid

import redis
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.core.redis import get_redis
from app.core.request_utils import client_ip as _client_ip
from app.models.user import User
from app.schemas.auth import (
    EmailVerifyConfirm,
    EmailVerifyRequest,
    LanguageUpdate,
    LogoutAllResponse,
    LogoutRequest,
    MeResponse,
    PhoneChangeConfirm,
    PhoneChangeRequest,
    RefreshRequest,
    RolesResponse,
    SelectRoleRequest,
    SendOtpRequest,
    SessionRead,
    TokenResponse,
    UserSummary,
    VerifyOtpRequest,
    selectable_roles,
)
from app.schemas.base import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> AuthService:
    return AuthService(db, redis_client)


def _to_token_response(tokens, user: User, *, is_new_user: bool | None = None) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
        user=UserSummary(id=user.id, phone=user.phone, role=user.role),
        is_new_user=is_new_user,
    )


@router.post(
    "/send-otp",
    response_model=MessageResponse,
    summary="Send a one-time password to a phone number",
    description=(
        "Accepts an Uzbek phone number in any common format (90 123 45 67, "
        "+998901234567, 998901234567) and sends a 6-digit OTP that expires "
        "in OTP_EXPIRE_SECONDS. Rate-limited per phone and per IP. In "
        "development (OTP_PROVIDER=console) the code is written to the "
        "server log instead of being sent anywhere — it is never returned "
        "in this response, in dev or prod."
    ),
    responses={
        400: {"description": "INVALID_PHONE"},
        429: {"description": "OTP_RATE_LIMIT or OTP_TOO_MANY_ATTEMPTS"},
    },
)
def send_otp(
    payload: SendOtpRequest, request: Request, auth: AuthService = Depends(get_auth_service)
) -> MessageResponse:
    auth.send_otp(payload.phone, _client_ip(request))
    return MessageResponse(message="OTP sent")


@router.post(
    "/verify-otp",
    response_model=TokenResponse,
    summary="Verify an OTP and receive access/refresh tokens",
    description=(
        "Verifies the code sent by /send-otp. If no user exists for this "
        "phone number yet, one is created (with no role) and `is_new_user` "
        "is true — the client should then call /auth/select-role."
    ),
    responses={
        400: {"description": "OTP_EXPIRED or INVALID_OTP"},
        403: {"description": "ACCOUNT_DISABLED"},
        429: {"description": "OTP_TOO_MANY_ATTEMPTS"},
    },
)
def verify_otp(
    payload: VerifyOtpRequest, request: Request, auth: AuthService = Depends(get_auth_service)
) -> TokenResponse:
    result = auth.verify_otp(
        payload.phone,
        payload.code,
        device_info=request.headers.get("user-agent"),
        ip=_client_ip(request),
    )
    return _to_token_response(result.tokens, result.user, is_new_user=result.is_new_user)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate a refresh token for a new access/refresh pair",
    description="The refresh token used here is revoked and replaced — refresh token rotation.",
    responses={401: {"description": "INVALID_REFRESH_TOKEN or TOKEN_EXPIRED"}},
)
def refresh(
    payload: RefreshRequest, request: Request, auth: AuthService = Depends(get_auth_service)
) -> TokenResponse:
    pair, user = auth.refresh(
        payload.refresh_token,
        device_info=request.headers.get("user-agent"),
        ip=_client_ip(request),
    )
    return _to_token_response(pair, user)


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke a single refresh token (log out of this session)",
)
def logout(
    payload: LogoutRequest, auth: AuthService = Depends(get_auth_service)
) -> MessageResponse:
    auth.logout(payload.refresh_token)
    return MessageResponse(message="Logged out")


@router.post(
    "/logout-all",
    response_model=LogoutAllResponse,
    summary="Revoke every refresh token for the current user (log out everywhere)",
)
def logout_all(
    auth: AuthService = Depends(get_auth_service), user: User = Depends(get_current_active_user)
) -> LogoutAllResponse:
    count = auth.logout_all(user.id)
    return LogoutAllResponse(message="All sessions revoked", revoked_count=count)


@router.get(
    "/sessions",
    response_model=list[SessionRead],
    summary="List my active sessions (Phase 14 spec §76-77)",
)
def list_sessions(
    auth: AuthService = Depends(get_auth_service), user: User = Depends(get_current_active_user)
) -> list[SessionRead]:
    return [SessionRead.model_validate(s) for s in auth.list_sessions(user.id)]


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    summary="Revoke one session (log out that device)",
    responses={404: {"description": "SESSION_NOT_FOUND"}},
)
def revoke_session(
    session_id: uuid.UUID,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> MessageResponse:
    auth.revoke_session(user.id, session_id)
    return MessageResponse(message="Session revoked")


@router.post(
    "/phone/change-request",
    response_model=MessageResponse,
    summary="Request an OTP to change my phone number",
    responses={409: {"description": "DUPLICATE_PHONE"}, 429: {"description": "OTP_RATE_LIMIT"}},
)
def request_phone_change(
    payload: PhoneChangeRequest,
    request: Request,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> MessageResponse:
    auth.request_phone_change(user, payload.new_phone, _client_ip(request))
    return MessageResponse(message="OTP sent to the new number")


@router.post(
    "/phone/change-confirm",
    response_model=MeResponse,
    summary="Confirm a phone number change with the OTP sent to the new number",
    responses={
        400: {"description": "OTP_EXPIRED or INVALID_OTP"},
        409: {"description": "DUPLICATE_PHONE"},
    },
)
def confirm_phone_change(
    payload: PhoneChangeConfirm,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> User:
    return auth.confirm_phone_change(user, payload.new_phone, payload.code)


@router.put(
    "/language",
    response_model=MeResponse,
    summary="Set my preferred notification language",
)
def update_language(
    payload: LanguageUpdate,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> User:
    return auth.update_language(user, payload.preferred_language)


@router.post(
    "/email/verify-request",
    response_model=MessageResponse,
    summary="Attach an email and request a verification token",
    responses={409: {"description": "DUPLICATE_EMAIL"}},
)
def request_email_verification(
    payload: EmailVerifyRequest,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> MessageResponse:
    auth.request_email_verification(user, payload.email)
    return MessageResponse(message="Verification email sent")


@router.post(
    "/email/verify-confirm",
    response_model=MeResponse,
    summary="Confirm an email with the emailed token",
    responses={400: {"description": "INVALID_EMAIL_TOKEN or EMAIL_TOKEN_EXPIRED"}},
)
def confirm_email_verification(
    payload: EmailVerifyConfirm, auth: AuthService = Depends(get_auth_service)
) -> User:
    return auth.confirm_email_verification(payload.token)


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get the current authenticated user",
)
def me(user: User = Depends(get_current_active_user)) -> User:
    return user


@router.post(
    "/select-role",
    response_model=MeResponse,
    summary="Choose FARMER/BUYER/DRIVER and create the matching profile",
    description=(
        "One-time — a role, once set, cannot be changed through this "
        "endpoint. ADMIN cannot be self-selected; it is only ever granted "
        "via seed data or a secure internal operation."
    ),
    responses={400: {"description": "INVALID_ROLE — role already set, or ADMIN was requested"}},
)
def select_role(
    payload: SelectRoleRequest,
    auth: AuthService = Depends(get_auth_service),
    user: User = Depends(get_current_active_user),
) -> User:
    return auth.select_role(user, payload)


@router.get(
    "/roles",
    response_model=RolesResponse,
    summary="List the roles selectable through /auth/select-role",
)
def roles() -> RolesResponse:
    return RolesResponse(roles=list(selectable_roles()))
