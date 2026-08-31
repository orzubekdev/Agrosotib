from sqlalchemy import select

from app.models.platform_setting import FeatureFlag, PlatformSetting
from app.repositories.base import BaseRepository


class PlatformSettingRepository(BaseRepository[PlatformSetting]):
    model = PlatformSetting

    def get(self, key: str) -> PlatformSetting | None:  # type: ignore[override]
        """`key` is the PK (a str), not a UUID — shadows BaseRepository.get()
        on purpose, same override shape `db.get(model, pk)` supports for any
        primary key type."""
        return self.db.get(PlatformSetting, key)

    def list_all(self) -> list[PlatformSetting]:
        return list(self.db.scalars(select(PlatformSetting).order_by(PlatformSetting.key)))


class FeatureFlagRepository(BaseRepository[FeatureFlag]):
    model = FeatureFlag

    def get(self, key: str) -> FeatureFlag | None:  # type: ignore[override]
        return self.db.get(FeatureFlag, key)

    def list_all(self) -> list[FeatureFlag]:
        return list(self.db.scalars(select(FeatureFlag).order_by(FeatureFlag.key)))

    def is_enabled(self, key: str, *, default: bool = False) -> bool:
        flag = self.get(key)
        return flag.is_enabled if flag is not None else default
