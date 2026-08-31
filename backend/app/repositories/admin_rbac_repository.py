import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import joinedload

from app.models.admin_rbac import (
    AdminRefreshToken,
    AdminRole,
    AdminUser,
    Permission,
    RolePermission,
)
from app.models.enums import AdminRoleName
from app.repositories.base import BaseRepository


class AdminRoleRepository(BaseRepository[AdminRole]):
    model = AdminRole

    def get_by_name(self, name: AdminRoleName) -> AdminRole | None:
        return self.db.scalars(select(AdminRole).where(AdminRole.name == name)).first()

    def list_all(self) -> list[AdminRole]:
        return list(self.db.scalars(select(AdminRole).order_by(AdminRole.name)))

    def permission_codes(self, admin_role_id: uuid.UUID) -> set[str]:
        stmt = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.admin_role_id == admin_role_id)
        )
        return set(self.db.scalars(stmt))


class PermissionRepository(BaseRepository[Permission]):
    model = Permission

    def get_by_code(self, code: str) -> Permission | None:
        return self.db.scalars(select(Permission).where(Permission.code == code)).first()

    def list_all(self) -> list[Permission]:
        return list(self.db.scalars(select(Permission).order_by(Permission.code)))


class AdminUserRepository(BaseRepository[AdminUser]):
    model = AdminUser

    def get_by_email(self, email: str) -> AdminUser | None:
        return self.db.scalars(
            select(AdminUser)
            .options(joinedload(AdminUser.user), joinedload(AdminUser.admin_role))
            .where(AdminUser.email == email.lower())
        ).first()

    def get_with_role(self, admin_user_id: uuid.UUID) -> AdminUser | None:
        return self.db.scalars(
            select(AdminUser)
            .options(joinedload(AdminUser.user), joinedload(AdminUser.admin_role))
            .where(AdminUser.id == admin_user_id)
        ).first()

    def get_by_user_id(self, user_id: uuid.UUID) -> AdminUser | None:
        return self.db.scalars(select(AdminUser).where(AdminUser.user_id == user_id)).first()

    def list_paginated(
        self,
        *,
        admin_role_id: uuid.UUID | None = None,
        search: str | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[AdminUser], int]:
        stmt = select(AdminUser).options(
            joinedload(AdminUser.user), joinedload(AdminUser.admin_role)
        )
        if admin_role_id is not None:
            stmt = stmt.where(AdminUser.admin_role_id == admin_role_id)
        if search:
            like = f"%{search}%"
            stmt = stmt.where(AdminUser.email.ilike(like))
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        stmt = (
            stmt.order_by(AdminUser.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.db.scalars(stmt).unique()), total

    def daily_signup_counts(self, date_from: date, date_to: date) -> dict[date, int]:
        stmt = (
            select(func.date(AdminUser.created_at), func.count())
            .where(func.date(AdminUser.created_at).between(date_from, date_to))
            .group_by(func.date(AdminUser.created_at))
        )
        return dict(self.db.execute(stmt).all())


class AdminRefreshTokenRepository(BaseRepository[AdminRefreshToken]):
    """Mirrors `app.repositories.auth_repository.RefreshTokenRepository`
    exactly, scoped to `admin_users.id` instead of `users.id`."""

    model = AdminRefreshToken

    def get_by_hash(self, token_hash: str) -> AdminRefreshToken | None:
        return self.db.scalars(
            select(AdminRefreshToken).where(AdminRefreshToken.token_hash == token_hash)
        ).first()

    def get_valid_by_hash(self, token_hash: str) -> AdminRefreshToken | None:
        now = datetime.now(UTC)
        return self.db.scalars(
            select(AdminRefreshToken).where(
                AdminRefreshToken.token_hash == token_hash,
                AdminRefreshToken.revoked_at.is_(None),
                AdminRefreshToken.expires_at > now,
            )
        ).first()

    def revoke(self, token: AdminRefreshToken) -> None:
        token.revoked_at = datetime.now(UTC)
        self.db.flush()

    def revoke_all_for_admin_user(self, admin_user_id: uuid.UUID) -> int:
        result = self.db.execute(
            update(AdminRefreshToken)
            .where(
                AdminRefreshToken.admin_user_id == admin_user_id,
                AdminRefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        self.db.flush()
        return result.rowcount or 0
