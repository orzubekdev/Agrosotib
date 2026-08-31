from datetime import date

from sqlalchemy import func, or_, select

from app.models.enums import UserAccountStatus, UserRole
from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    def get_by_phone(self, phone: str) -> User | None:
        return self.db.scalars(select(User).where(User.phone == phone)).first()

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalars(select(User).where(User.email == email)).first()

    def list_active_by_role(self, role: UserRole) -> list[User]:
        return list(
            self.db.scalars(select(User).where(User.role == role, User.is_active.is_(True)))
        )

    def list_admin_paginated(
        self,
        *,
        role: UserRole | None = None,
        status: UserAccountStatus | None = None,
        search: str | None = None,
        created_after: date | None = None,
        created_before: date | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[User], int]:
        """Generic admin user list (spec §7) — search across name/phone.
        `users` has no email column (phone+OTP is the only marketplace
        identity), so "search: name, phone, email" (spec) is name+phone
        here; `AdminUser.email` search is a separate concern
        (AdminUserRepository, back-office accounts only)."""
        stmt = select(User)
        if role is not None:
            stmt = stmt.where(User.role == role)
        if status is not None:
            stmt = stmt.where(User.status == status)
        if created_after is not None:
            stmt = stmt.where(User.created_at >= created_after)
        if created_before is not None:
            stmt = stmt.where(User.created_at <= created_before)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern)))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(User.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_by_role(self, role: UserRole) -> int:
        return self.db.scalar(select(func.count()).select_from(User).where(User.role == role)) or 0

    def count_new_since(self, since: date, *, role: UserRole | None = None) -> int:
        stmt = select(func.count()).select_from(User).where(func.date(User.created_at) >= since)
        if role is not None:
            stmt = stmt.where(User.role == role)
        return self.db.scalar(stmt) or 0

    def daily_signup_counts(
        self, date_from: date, date_to: date, *, role: UserRole | None = None
    ) -> dict[date, int]:
        stmt = (
            select(func.date(User.created_at), func.count())
            .where(func.date(User.created_at).between(date_from, date_to))
            .group_by(func.date(User.created_at))
        )
        if role is not None:
            stmt = stmt.where(User.role == role)
        return dict(self.db.execute(stmt).all())
