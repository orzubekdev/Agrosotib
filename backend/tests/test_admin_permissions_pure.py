"""Pure logic — no DB needed. The permission catalog structure itself is
what spec §76's role-separation tests ultimately depend on; this verifies
the catalog is internally consistent before any DB-backed test exercises it
end to end (tests #30-32)."""

from app.core.permissions import PERMISSIONS, ROLE_DEFAULT_PERMISSIONS
from app.models.enums import AdminRoleName


def test_every_role_has_a_permission_set():
    for role in AdminRoleName:
        assert role in ROLE_DEFAULT_PERMISSIONS
        assert isinstance(ROLE_DEFAULT_PERMISSIONS[role], set)


def test_every_granted_permission_code_is_in_the_catalog():
    for codes in ROLE_DEFAULT_PERMISSIONS.values():
        assert codes.issubset(PERMISSIONS.keys())


def test_super_admin_has_every_permission():
    assert ROLE_DEFAULT_PERMISSIONS[AdminRoleName.SUPER_ADMIN] == set(PERMISSIONS.keys())


def test_admin_lacks_only_the_reserved_super_admin_powers():
    # Phase 19 added experiments.manage as a fourth SUPER_ADMIN-only power
    # (spec §36: platform-level A/B config), alongside the original three
    # "operate the operators / the platform itself" powers from Phase 11.
    admin = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.ADMIN]
    reserved = {
        "admin_users.manage",
        "settings.manage",
        "feature_flags.manage",
        "experiments.manage",
    }
    assert admin == set(PERMISSIONS.keys()) - reserved


def test_moderator_cannot_touch_finance():
    moderator = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.MODERATOR]
    finance_codes = {"payments.read", "refunds.manage", "payouts.manage", "wallets.read"}
    assert moderator.isdisjoint(finance_codes)


def test_finance_manager_cannot_verify_drivers():
    finance_manager = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.FINANCE_MANAGER]
    assert "drivers.verify" not in finance_manager
    assert "drivers.suspend" not in finance_manager
    assert "farmers.verify" not in finance_manager
    assert "products.moderate" not in finance_manager


def test_finance_manager_has_the_finance_permissions():
    finance_manager = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.FINANCE_MANAGER]
    for code in ("payments.read", "refunds.manage", "payouts.manage", "wallets.read"):
        assert code in finance_manager


def test_logistics_manager_cannot_touch_finance_or_moderation():
    logistics = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.LOGISTICS_MANAGER]
    assert logistics.isdisjoint({"payments.read", "refunds.manage", "payouts.manage"})
    assert "products.moderate" not in logistics
    assert "settings.manage" not in logistics


def test_support_manager_is_narrow():
    support = ROLE_DEFAULT_PERMISSIONS[AdminRoleName.SUPPORT_MANAGER]
    assert "support.manage" in support
    assert support.isdisjoint({"payments.read", "drivers.verify", "farmers.verify"})


def test_no_role_can_manage_settings_except_super_admin():
    for role, codes in ROLE_DEFAULT_PERMISSIONS.items():
        if role == AdminRoleName.SUPER_ADMIN:
            assert "settings.manage" in codes
        else:
            assert "settings.manage" not in codes
