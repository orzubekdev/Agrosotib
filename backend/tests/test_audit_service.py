"""Audit log — append-only, keyed to either an AdminUser or a legacy user
(Phase 11 spec §44-46, tests #22). DB required."""

from app.core.dependencies import AdminPrincipal
from app.models.enums import AdminRoleName, UserRole
from app.services.audit_service import AuditService
from tests.factories import make_admin_user, make_user


def test_log_writes_admin_id_for_a_new_admin_user(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    db.commit()
    principal = AdminPrincipal(user=admin.user, admin_user=admin, permissions={"users.block"})

    entry = AuditService(db).log(
        principal,
        action="USER_STATUS_BLOCKED",
        entity_type="user",
        old_value={"status": "ACTIVE"},
        new_value={"status": "BLOCKED"},
    )
    assert entry.admin_id == admin.id
    assert entry.performed_by_user_id == admin.user_id


def test_log_writes_performed_by_user_id_only_for_a_legacy_admin(db):
    legacy_user = make_user(db, UserRole.ADMIN)
    db.commit()
    principal = AdminPrincipal(user=legacy_user, admin_user=None, permissions=None)

    entry = AuditService(db).log(principal, action="USER_STATUS_BLOCKED", entity_type="user")
    assert entry.admin_id is None
    assert entry.performed_by_user_id == legacy_user.id


def test_list_paginated_filters_by_action(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    db.commit()
    principal = AdminPrincipal(user=admin.user, admin_user=admin, permissions=None)
    service = AuditService(db)
    service.log(principal, action="ACTION_A", entity_type="user")
    service.log(principal, action="ACTION_B", entity_type="user")

    items, total = service.list_paginated(action="ACTION_A", page=1, page_size=20)
    assert total == 1
    assert items[0].action == "ACTION_A"
