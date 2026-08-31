"""Platform settings + feature flags (Phase 11 spec §54-58, tests #23-25).
DB required."""

import pytest

from app.core.exceptions import (
    FeatureFlagNotFoundError,
    InvalidSettingValueError,
    SettingNotFoundError,
)
from app.services.settings_service import SettingsService


def test_ensure_seeded_creates_the_full_catalog(db):
    service = SettingsService(db)
    service.ensure_seeded()
    settings = service.list_settings()
    flags = service.list_flags()
    assert any(s.key == "commission_rate" for s in settings)
    assert any(f.key == "MAINTENANCE_MODE" for f in flags)


def test_ensure_seeded_is_idempotent(db):
    service = SettingsService(db)
    service.ensure_seeded()
    service.ensure_seeded()
    settings = service.list_settings()
    keys = [s.key for s in settings]
    assert len(keys) == len(set(keys))


def test_update_setting_rejects_an_invalid_decimal(db):
    service = SettingsService(db)
    service.ensure_seeded()
    with pytest.raises(InvalidSettingValueError):
        service.update_setting("commission_rate", "not-a-number", updated_by=None)


def test_update_setting_accepts_a_valid_decimal(db):
    service = SettingsService(db)
    service.ensure_seeded()
    updated = service.update_setting("commission_rate", "0.07", updated_by=None)
    assert updated.value == "0.07"


def test_get_setting_raises_for_unknown_key(db):
    with pytest.raises(SettingNotFoundError):
        SettingsService(db).get_setting("does_not_exist")


def test_maintenance_mode_defaults_to_disabled(db):
    service = SettingsService(db)
    service.ensure_seeded()
    assert service.is_maintenance_mode() is False


def test_set_flag_toggles_maintenance_mode(db):
    service = SettingsService(db)
    service.ensure_seeded()
    service.set_flag("MAINTENANCE_MODE", True, updated_by=None)
    assert service.is_maintenance_mode() is True


def test_set_flag_raises_for_unknown_key(db):
    with pytest.raises(FeatureFlagNotFoundError):
        SettingsService(db).set_flag("NOT_A_REAL_FLAG", True, updated_by=None)
