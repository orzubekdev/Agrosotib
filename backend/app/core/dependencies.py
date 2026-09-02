"""FastAPI auth dependencies — get_current_user / get_current_active_user /
require_role(). Wire these into any protected router with `Depends(...)`."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import (
    AccountDisabledError,
    AdminAccountBlockedError,
    AppError,
    BuyerNotFoundError,
    BuyerSuspendedError,
    DriverLogisticsDisabledError,
    DriverNotApprovedError,
    DriverNotFoundError,
    DriverSuspendedError,
    ForbiddenError,
    InsufficientPermissionError,
    SellerNotApprovedError,
    SellerNotFoundError,
    SellerSuspendedError,
    UnauthorizedError,
)
from app.core.security import TokenType, decode_token
from app.models.admin_rbac import AdminUser
from app.models.buyer import BuyerProfile
from app.models.driver import DriverProfile
from app.models.enums import (
    AdminUserStatus,
    BuyerStatus,
    DriverAdminStatus,
    FarmerStatus,
    UserRole,
    VerificationStatus,
)
from app.models.farmer import SellerProfile
from app.models.user import User
from app.repositories.admin_rbac_repository import AdminRoleRepository, AdminUserRepository
from app.repositories.buyer_repository import BuyerProfileRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.farmer_repository import SellerProfileRepository
from app.repositories.user_repository import UserRepository

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise UnauthorizedError("Missing bearer token")

    payload = decode_token(credentials.credentials, expected_type=TokenType.ACCESS)

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Malformed token") from exc

    user = UserRepository(db).get(user_id)
    if user is None:
        raise UnauthorizedError("User no longer exists")
    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_active:
        raise AccountDisabledError("Account is disabled")
    return user


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Same as `get_current_user`, but returns None instead of 401ing —
    for public endpoints (marketplace search, Phase 12 spec §7) that behave
    slightly differently for a logged-in buyer without requiring auth."""
    if credentials is None:
        return None
    try:
        payload = decode_token(credentials.credentials, expected_type=TokenType.ACCESS)
        user_id = uuid.UUID(payload["sub"])
    except (AppError, KeyError, ValueError):
        return None
    return UserRepository(db).get(user_id)


def get_current_buyer_id_optional(
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> uuid.UUID | None:
    """Resolves to the caller's BuyerProfile.id only if they're an
    authenticated buyer — None for anonymous callers or any other role, so
    callers never need to distinguish "not logged in" from "logged in as a
    farmer/driver" (search history only makes sense for buyers)."""
    if user is None or user.role != UserRole.BUYER:
        return None
    buyer = BuyerProfileRepository(db).get_by_user_id(user.id)
    return buyer.id if buyer else None


def require_role(*roles: UserRole) -> Callable[[User], User]:
    """Depends(require_role(UserRole.SELLER, UserRole.BUYER)) — 401 if
    unauthenticated, 403 if authenticated with the wrong role."""

    def dependency(user: User = Depends(get_current_active_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError("You do not have access to this resource")
        return user

    return dependency


def get_current_seller_profile(
    user: User = Depends(require_role(UserRole.SELLER)),
    db: Session = Depends(get_db),
) -> SellerProfile:
    """Any authenticated SELLER, regardless of verification/suspension —
    profile/farm management is how a PENDING seller gets to APPROVED in the
    first place, so it can't require approval itself. (Phase 23: checks
    UserRole.SELLER, not the retired UserRole.FARMER — every persisted
    FARMER row was migrated to SELLER, see docs/PHASE_23_FARMER_TO_SELLER.md.)"""
    farmer = SellerProfileRepository(db).get_by_user_id(user.id)
    if farmer is None:
        raise SellerNotFoundError("Seller profile not found")
    return farmer


def require_approved_seller(
    farmer: SellerProfile = Depends(get_current_seller_profile),
) -> SellerProfile:
    """For Phase 5+ (product listing, order acceptance, ...): a seller must be
    APPROVED and not SUSPENDED before they can actually sell anything
    (docs/business-logic.md §8, Phase 4 spec §13/§25)."""
    if farmer.verification_status != VerificationStatus.APPROVED:
        raise SellerNotApprovedError("Seller account has not been approved yet")
    if farmer.status == FarmerStatus.SUSPENDED:
        raise SellerSuspendedError("Seller account is suspended")
    return farmer


def require_buyer(
    user: User = Depends(require_role(UserRole.BUYER)),
    db: Session = Depends(get_db),
) -> BuyerProfile:
    """Any authenticated BUYER, regardless of status — a suspended buyer can
    still view/manage their own profile and addresses (Phase 5 spec §19)."""
    buyer = BuyerProfileRepository(db).get_by_user_id(user.id)
    if buyer is None:
        raise BuyerNotFoundError("Buyer profile not found")
    return buyer


def require_active_buyer(buyer: BuyerProfile = Depends(require_buyer)) -> BuyerProfile:
    """For purchase-adjacent actions (favorites now; cart/orders in Phase 6-7):
    a suspended buyer is blocked (Phase 5 spec §19)."""
    if buyer.status == BuyerStatus.SUSPENDED:
        raise BuyerSuspendedError("Buyer account is suspended")
    return buyer


def get_current_driver_profile(
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
) -> DriverProfile:
    """Any authenticated DRIVER, regardless of verification — profile/vehicle
    management is how a PENDING driver gets to APPROVED in the first place
    (mirrors get_current_seller_profile, Phase 4)."""
    driver = DriverProfileRepository(db).get_by_user_id(user.id)
    if driver is None:
        raise DriverNotFoundError("Driver profile not found")
    return driver


def require_approved_driver(
    driver: DriverProfile = Depends(get_current_driver_profile),
) -> DriverProfile:
    """For anything delivery-adjacent (going AVAILABLE, receiving offers,
    Phase 8 spec §3): a driver must be APPROVED first, and (Phase 11 spec
    §14) not admin-suspended — mirrors require_approved_seller()."""
    if driver.verification_status != VerificationStatus.APPROVED:
        raise DriverNotApprovedError("Driver account has not been approved yet")
    if driver.admin_status == DriverAdminStatus.SUSPENDED:
        raise DriverSuspendedError("Driver account is suspended")
    return driver


# --- Phase 11: admin panel RBAC ---------------------------------------------


@dataclass
class AdminPrincipal:
    """The authenticated caller behind any `/admin/*` Phase 11 endpoint.

    `user` is always a real `users.id`-backed `User` — needed so every
    audit-log write (this phase's `AuditLog`, and the pre-existing simpler
    `AdminAction` from Phase 4+) can FK to a real row regardless of which of
    the two admin auth paths issued the caller's token.

    `permissions` is `None` for a *legacy* caller — a plain `User(role=
    ADMIN)` access token with no matching `AdminUser` profile (every admin
    account that existed before Phase 11, e.g. the seed admin). `None` means
    "full access, unconditionally" — the exact behavior `require_role
    (UserRole.ADMIN)` already had, so this is 100% backward compatible: no
    existing test or endpoint changes behavior for a legacy admin token.

    A caller authenticated through the new `/admin/auth/login` (email +
    password) always has a concrete `admin_user` + `permissions` set,
    checked by `require_permission()` below — this is what makes
    MODERATOR/FINANCE_MANAGER/LOGISTICS_MANAGER/SUPPORT_MANAGER actually
    mean something (spec §76)."""

    user: User
    admin_user: AdminUser | None
    permissions: set[str] | None


def get_current_admin_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AdminPrincipal:
    if credentials is None:
        raise UnauthorizedError("Missing bearer token")

    # No `expected_type` here on purpose — this is the one place both token
    # families are legitimately accepted; which one it is decides the path
    # below.
    payload = decode_token(credentials.credentials)
    token_type = payload.get("type")

    try:
        subject_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Malformed token") from exc

    if token_type == TokenType.ADMIN_ACCESS.value:
        admin_user = AdminUserRepository(db).get_with_role(subject_id)
        if admin_user is None:
            raise UnauthorizedError("Admin account no longer exists")
        if admin_user.status == AdminUserStatus.BLOCKED:
            raise AdminAccountBlockedError("Admin account is blocked")
        permissions = AdminRoleRepository(db).permission_codes(admin_user.admin_role_id)
        return AdminPrincipal(user=admin_user.user, admin_user=admin_user, permissions=permissions)

    if token_type == TokenType.ACCESS.value:
        user = UserRepository(db).get(subject_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("User no longer exists")
        if user.role != UserRole.ADMIN:
            raise ForbiddenError("You do not have access to this resource")
        # Legacy grandfather (see AdminPrincipal docstring) — full access,
        # identical to the pre-Phase-11 require_role(UserRole.ADMIN) gate.
        return AdminPrincipal(user=user, admin_user=None, permissions=None)

    raise UnauthorizedError("Unexpected token type")


def require_permission(*codes: str) -> Callable[..., User]:
    """`Depends(require_permission("farmers.verify"))` — drop-in replacement
    for `Depends(require_role(UserRole.ADMIN))` (same `User` return type, so
    every existing call site's `admin.id`/`admin_user_id` usage keeps
    working unchanged): 401 unauthenticated, 403 if the caller lacks one of
    the required permissions. A legacy-grandfathered caller (see
    `AdminPrincipal`) always passes."""

    def dependency(principal: AdminPrincipal = Depends(get_current_admin_principal)) -> User:
        if principal.permissions is not None and not set(codes).issubset(principal.permissions):
            raise InsufficientPermissionError(f"Missing required permission: {', '.join(codes)}")
        return principal.user

    return dependency


def require_driver_logistics_enabled() -> None:
    """Phase 25 master gate — `Depends(require_driver_logistics_enabled)`,
    applied either at `include_router(..., dependencies=[...])` for a
    driver/delivery-only router, or directly on one endpoint's own
    `dependencies=[...]` when it lives inside an otherwise-generic router
    (e.g. buyer_orders.py's driver-location/retry-driver-search routes).
    Takes no `user` param and needs no auth dependency of its own, so it
    resolves (and can 404) before any role check — every caller, including
    an unauthenticated one, sees the same 404 when the flag is off; see
    docs/PHASE_25_DRIVER_DORMANCY.md."""
    if not get_settings().driver_logistics_enabled:
        raise DriverLogisticsDisabledError("Driver/logistics is not available")


def require_admin_principal(*codes: str) -> Callable[..., AdminPrincipal]:
    """Same permission check as `require_permission()`, but returns the full
    `AdminPrincipal` — for the (Phase 11-only) endpoints that need
    `admin_user`/`permissions` themselves, e.g. to write this phase's
    `AuditLog.admin_id`."""

    def dependency(
        principal: AdminPrincipal = Depends(get_current_admin_principal),
    ) -> AdminPrincipal:
        if principal.permissions is not None and not set(codes).issubset(principal.permissions):
            raise InsufficientPermissionError(f"Missing required permission: {', '.join(codes)}")
        return principal

    return dependency
