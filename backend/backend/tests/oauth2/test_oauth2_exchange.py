import json

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from backend.app.admin.schema.token import GetLoginToken
from backend.plugin.oauth2.service.oauth2_service import OAuth2LoginExchange, OAuth2Service
from backend.plugin.oauth2.service.state_cookie import set_state_cookie, verify_state_cookie
from fastapi import Response
from starlette.requests import Request
from backend.common.exception.errors import ForbiddenError


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def setex(self, key: str, _ttl: int, value: str) -> None:
        self.values[key] = value

    async def getdel(self, key: str) -> str | None:
        return self.values.pop(key, None)


def _exchange() -> OAuth2LoginExchange:
    expires = datetime.now(UTC) + timedelta(minutes=5)
    user = SimpleNamespace(
        id=1,
        uuid='user-uuid',
        username='oauth-user',
        nickname='OAuth User',
        avatar=None,
        email='oauth@example.com',
        phone=None,
        status=1,
        is_superuser=False,
        is_staff=False,
        is_multi_login=True,
        dept_id=None,
        join_time=datetime.now(UTC),
        last_login_time=None,
    )
    token = GetLoginToken(
        access_token='secret-access-token',
        access_token_expire_time=expires,
        session_uuid='secret-session-uuid',
        user=user,
    )
    return OAuth2LoginExchange(
        login_token=token,
        refresh_token='secret-refresh-token',
        refresh_token_expire_time=expires,
    )


@pytest.mark.anyio
async def test_oauth_exchange_code_is_single_use(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = FakeRedis()
    monkeypatch.setattr('backend.plugin.oauth2.service.oauth2_service.redis_client', redis)
    monkeypatch.setattr(
        'backend.plugin.oauth2.service.oauth2_service.settings.OAUTH2_EXCHANGE_REDIS_PREFIX',
        'test:oauth',
    )
    monkeypatch.setattr('backend.plugin.oauth2.service.oauth2_service.settings.OAUTH2_EXCHANGE_EXPIRE_SECONDS', 60)

    code = await OAuth2Service.create_exchange_code(_exchange())

    assert 'secret-access-token' not in code
    assert 'secret-session-uuid' not in code
    stored = json.loads(redis.values[f'test:oauth:{code}'])
    assert stored['login_token']['access_token'] == 'secret-access-token'

    consumed = await OAuth2Service.consume_exchange_code(code)
    assert consumed.login_token.access_token == 'secret-access-token'
    with pytest.raises(ValueError, match='无效或已过期'):
        await OAuth2Service.consume_exchange_code(code)


def test_oauth_state_cookie_binds_callback_to_browser() -> None:
    response = Response()
    set_state_cookie(response, 'browser-state')
    assert 'HttpOnly' in response.headers['set-cookie']
    assert 'SameSite=lax' in response.headers['set-cookie']

    def request(cookie: str) -> Request:
        return Request({'type': 'http', 'headers': [(b'cookie', cookie.encode())]})

    verify_state_cookie(request('fba_oauth2_state=browser-state'), 'browser-state')
    with pytest.raises(ForbiddenError):
        verify_state_cookie(request('fba_oauth2_state=attacker-state'), 'browser-state')
    with pytest.raises(ForbiddenError):
        verify_state_cookie(request(''), 'browser-state')
