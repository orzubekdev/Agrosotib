"""require_role() authorization logic — exercised directly with a stand-in
user object, no FastAPI request cycle or DB needed."""

from types import SimpleNamespace

import pytest

from app.core.dependencies import require_role
from app.core.exceptions import ForbiddenError
from app.models.enums import UserRole


def _user(role: UserRole | None):
    return SimpleNamespace(role=role)


def test_allows_matching_role():
    dependency = require_role(UserRole.FARMER)
    user = _user(UserRole.FARMER)
    assert dependency(user) is user


def test_allows_any_of_multiple_roles():
    dependency = require_role(UserRole.FARMER, UserRole.BUYER)
    assert dependency(_user(UserRole.BUYER)) is not None
    assert dependency(_user(UserRole.FARMER)) is not None


def test_rejects_wrong_role_with_forbidden():
    dependency = require_role(UserRole.ADMIN)
    with pytest.raises(ForbiddenError):
        dependency(_user(UserRole.BUYER))


def test_rejects_user_with_no_role_selected_yet():
    dependency = require_role(UserRole.FARMER)
    with pytest.raises(ForbiddenError):
        dependency(_user(None))


def test_admin_only_dependency_rejects_every_other_role():
    dependency = require_role(UserRole.ADMIN)
    for role in (UserRole.FARMER, UserRole.BUYER, UserRole.DRIVER):
        with pytest.raises(ForbiddenError):
            dependency(_user(role))
