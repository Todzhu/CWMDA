import importlib

from types import SimpleNamespace
from typing import Any

import pytest

from fastapi import APIRouter
from fastapi.routing import APIRoute

from backend.app.admin.api.v1.sys import cloud_tool, data_rule, data_scope, dept, menu, role, user
from backend.common.exception.errors import AuthorizationError
from backend.common.security.jwt import superuser_verify

login_log = importlib.import_module('backend.app.admin.api.v1.log.login_log')
opera_log = importlib.import_module('backend.app.admin.api.v1.log.opera_log')
redis_monitor = importlib.import_module('backend.app.admin.api.v1.monitor.redis')


def _route(router: APIRouter, path: str, method: str = 'GET') -> APIRoute:
    return next(route for route in router.routes if route.path == path and method in route.methods)


def _has_dependency(route: APIRoute, dependency: Any) -> bool:
    return any(item.dependency is dependency for item in route.dependencies)


@pytest.mark.parametrize(
    ('router', 'path'),
    [
        (user.router, ''),
        (role.router, ''),
        (role.router, '/all'),
        (menu.router, ''),
        (dept.router, ''),
        (data_rule.router, ''),
        (data_scope.router, ''),
        (cloud_tool.router, ''),
        (redis_monitor.router, ''),
        (login_log.router, ''),
        (opera_log.router, ''),
    ],
)
def test_sensitive_read_routes_require_superuser(router: APIRouter, path: str) -> None:
    assert _has_dependency(_route(router, path), superuser_verify)


def test_sidebar_remains_available_to_authenticated_users() -> None:
    assert not _has_dependency(_route(menu.router, '/sidebar'), superuser_verify)


def test_user_can_read_self_but_not_another_user() -> None:
    own_request = SimpleNamespace(user=SimpleNamespace(id=7, is_superuser=False))
    admin_request = SimpleNamespace(user=SimpleNamespace(id=1, is_superuser=True))

    user._verify_user_read_access(own_request, 7)
    user._verify_user_read_access(admin_request, 7)
    with pytest.raises(AuthorizationError):
        user._verify_user_read_access(own_request, 8)
