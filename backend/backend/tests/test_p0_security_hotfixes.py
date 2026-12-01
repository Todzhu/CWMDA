from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fastapi.routing import APIRoute

from backend.app.admin.service import user_service as user_service_module
from backend.app.cloudTools.api.v1 import execute
from backend.common.enums import UserPermissionType
from backend.common.security import jwt as jwt_module
from backend.common.security.jwt import superuser_verify
from backend.core.conf import settings
from backend.plugin.code_generator.api.router import v1 as codegen_v1
from backend.plugin.code_generator.api.v1 import business as codegen_business
from backend.plugin.code_generator.api.v1 import column as codegen_column
from backend.plugin.code_generator.api.v1 import gen as codegen_gen
from backend.plugin.config.api.v1.sys import config as sys_config_api


class FakeUpload:
    def __init__(self, payload: bytes, *, filename: str = 'matrix.csv') -> None:
        self.filename = filename
        self.size = len(payload)
        self._payload = payload

    async def read(self, _size: int) -> bytes:
        payload, self._payload = self._payload, b''
        return payload


class FakeRedis:
    def __init__(self, keys: list[str] | None = None) -> None:
        self.store: dict[str, str] = {key: 'val' for key in (keys or [])}
        self.deleted_prefixes: list[tuple[str, Any]] = []
        self.deleted_keys: list[str] = []

    async def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.deleted_keys.append(key)
            self.store.pop(key, None)

    async def delete_prefix(self, prefix: str, exclude: str | list[str] | None = None) -> None:
        self.deleted_prefixes.append((prefix, exclude))
        exclude_set = set(exclude) if isinstance(exclude, list) else {exclude} if isinstance(exclude, str) else set()
        for key in list(self.store):
            if key.startswith(prefix) and key not in exclude_set:
                self.store.pop(key, None)


def _dependency_calls(route: APIRoute) -> list[Any]:
    return [dep.call for dep in route.dependant.dependencies]


@pytest.mark.anyio
async def test_upload_temp_file_succeeds_with_timestamps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    median_dir = tmp_path / 'median'
    monkeypatch.setattr(execute, 'MEDIAN_DIR', median_dir)

    resp = await execute.upload_temp_file(
        SimpleNamespace(user=SimpleNamespace(id=7)),
        FakeUpload(b'gene,score\nA,1.2\n', filename='input.csv'),
    )

    assert resp.code == 200
    assert resp.data is not None
    saved = Path(resp.data['temp_path'])
    assert saved.is_file()
    assert saved.read_bytes() == b'gene,score\nA,1.2\n'
    assert resp.data['original_name'] == 'input.csv'
    assert resp.data['created_at']
    assert resp.data['expires_at']


def test_code_generator_routes_require_superuser() -> None:
    assert any(dep.dependency is superuser_verify for dep in codegen_v1.dependencies)

    for module in (codegen_gen, codegen_business, codegen_column):
        for route in module.router.routes:
            if not isinstance(route, APIRoute):
                continue
            if 'GET' in route.methods:
                assert superuser_verify in _dependency_calls(route), f'{route.path} must require superuser'


def test_sys_config_read_routes_require_superuser_and_edit_perm_fixed() -> None:
    for route in sys_config_api.router.routes:
        if not isinstance(route, APIRoute):
            continue
        if 'GET' in route.methods:
            assert superuser_verify in _dependency_calls(route), f'{route.path} must require superuser'
        if 'PUT' in route.methods and route.path == '':
            perm_values = [
                getattr(dep.call, 'value', None)
                for dep in route.dependant.dependencies
                if hasattr(dep.call, 'value')
            ]
            assert 'sys:config:edit' in perm_values
            assert 'sys.config.edits' not in perm_values


@pytest.mark.anyio
async def test_jwt_single_login_does_not_revoke_other_users_with_shared_id_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_redis = FakeRedis([
        f'{settings.TOKEN_REDIS_PREFIX}:1:old-sess',
        f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:1:old-sess',
        f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:1:old-sess',
        f'{settings.TOKEN_REDIS_PREFIX}:10:other-sess',
        f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:10:other-sess',
        f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:10:other-sess',
        f'{settings.TOKEN_REDIS_PREFIX}:100:third-sess',
    ])
    monkeypatch.setattr(jwt_module, 'redis_client', fake_redis)

    token = await jwt_module.create_access_token(1, multi_login=False)
    await jwt_module.create_refresh_token(token.session_uuid, 1, multi_login=False)

    assert f'{settings.TOKEN_REDIS_PREFIX}:1:old-sess' not in fake_redis.store
    assert f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:1:old-sess' not in fake_redis.store
    assert f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:1:old-sess' not in fake_redis.store
    # Users 10 and 100 MUST remain untouched
    assert f'{settings.TOKEN_REDIS_PREFIX}:10:other-sess' in fake_redis.store
    assert f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:10:other-sess' in fake_redis.store
    assert f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:10:other-sess' in fake_redis.store
    assert f'{settings.TOKEN_REDIS_PREFIX}:100:third-sess' in fake_redis.store


@pytest.mark.anyio
async def test_user_service_token_revocation_and_multi_login_do_not_clobber_other_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_redis = FakeRedis([
        f'{settings.TOKEN_REDIS_PREFIX}:1:s1',
        f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:1:s1',
        f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:1:s1',
        f'{settings.JWT_USER_REDIS_PREFIX}:1',
        f'{settings.TOKEN_REDIS_PREFIX}:10:s10',
        f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:10:s10',
        f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:10:s10',
        f'{settings.JWT_USER_REDIS_PREFIX}:10',
    ])

    target_user = SimpleNamespace(id=1, password='old', is_multi_login=True)

    class FakeUserDao:
        async def get(self, _db: Any, pk: int) -> Any:
            return target_user if pk == 1 else None

        async def set_multi_login(self, _db: Any, _pk: int, *, multi_login: bool) -> int:
            target_user.is_multi_login = multi_login
            return 1

        async def delete(self, _db: Any, _pk: int) -> int:
            return 1

    monkeypatch.setattr(user_service_module, 'redis_client', fake_redis)
    monkeypatch.setattr(user_service_module, 'user_dao', FakeUserDao())

    # Admin (id=99) disables multi_login for user 1 -> should revoke user 1's tokens without touching user 10
    admin_request = SimpleNamespace(user=SimpleNamespace(id=99, is_multi_login=False))
    await user_service_module.user_service.update_permission(
        db=None,
        request=admin_request,
        pk=1,
        type=UserPermissionType.multi_login,
    )
    assert target_user.is_multi_login is False
    assert f'{settings.TOKEN_REDIS_PREFIX}:1:s1' not in fake_redis.store
    assert f'{settings.JWT_USER_REDIS_PREFIX}:1' not in fake_redis.store
    assert f'{settings.TOKEN_REDIS_PREFIX}:10:s10' in fake_redis.store
    assert f'{settings.JWT_USER_REDIS_PREFIX}:10' in fake_redis.store

    # Restore user 1 keys and test delete(pk=1) does not wipe user 10
    fake_redis.store[f'{settings.TOKEN_REDIS_PREFIX}:1:s2'] = 'val'
    fake_redis.store[f'{settings.JWT_USER_REDIS_PREFIX}:1'] = 'val'
    await user_service_module.user_service.delete(db=None, pk=1)
    assert f'{settings.TOKEN_REDIS_PREFIX}:1:s2' not in fake_redis.store
    assert f'{settings.JWT_USER_REDIS_PREFIX}:1' not in fake_redis.store
    assert f'{settings.TOKEN_REDIS_PREFIX}:10:s10' in fake_redis.store
    assert f'{settings.JWT_USER_REDIS_PREFIX}:10' in fake_redis.store
