from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.admin.api.v1.auth.auth import router
from backend.common.security.jwt import jwt_encode
from backend.core.conf import settings


def test_logout_revokes_the_session_without_a_live_login(monkeypatch):
    delete = AsyncMock()
    monkeypatch.setattr('backend.app.admin.service.auth_service.redis_client.delete', delete)
    app = FastAPI()
    app.include_router(router, prefix='/auth')
    token = jwt_encode({'sub': '7', 'session_uuid': 'fixture-session',
                        'exp': (datetime.now(timezone.utc) + timedelta(minutes=1)).timestamp()})
    with TestClient(app) as client:
        client.cookies.set(settings.COOKIE_REFRESH_TOKEN_KEY, 'fixture-refresh')
        response = client.post('/auth/logout', headers={'Authorization': f'Bearer {token}'})
    assert response.status_code == 200
    assert response.json()['code'] == 200
    assert delete.await_count == 3
    assert {call.args[0] for call in delete.await_args_list} == {
        f'{prefix}:7:fixture-session' for prefix in (
            settings.TOKEN_REDIS_PREFIX, settings.TOKEN_EXTRA_INFO_REDIS_PREFIX, settings.TOKEN_REFRESH_REDIS_PREFIX,
        )
    }


def test_swagger_password_login_is_not_exposed():
    app = FastAPI()
    app.include_router(router, prefix='/auth')
    assert TestClient(app).post('/auth/login/swagger', params={'username': 'admin', 'password': 'test'}).status_code == 404


def test_login_sets_refresh_cookie_with_request_context(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from fastapi import Response
    from starlette.background import BackgroundTasks
    from starlette.requests import Request

    from backend.app.admin.schema.user import AuthLoginParam
    from backend.app.admin.service import auth_service as auth_mod

    now = datetime.now(timezone.utc)
    fake_user = SimpleNamespace(
        id=9,
        uuid='u-9',
        username='alice@cwmda.com',
        nickname='Alice',
        email='alice@cwmda.com',
        phone=None,
        avatar=None,
        status=1,
        is_superuser=False,
        is_staff=True,
        is_multi_login=True,
        dept_id=1,
        join_time=now,
        last_login_time=now,
        dept=None,
        roles=[],
    )

    monkeypatch.setattr(auth_mod, 'load_login_config', AsyncMock())
    monkeypatch.setattr(auth_mod.settings, 'LOGIN_CAPTCHA_ENABLED', False)
    monkeypatch.setattr(auth_mod.auth_service, 'user_verify', AsyncMock(return_value=(fake_user, None)))
    monkeypatch.setattr(auth_mod.user_dao, 'update_login_time', AsyncMock())
    monkeypatch.setattr(
        auth_mod,
        'create_access_token',
        AsyncMock(
            return_value=SimpleNamespace(
                access_token='access-tok',
                access_token_expire_time=now + timedelta(minutes=30),
                session_uuid='sess-1',
            )
        ),
    )
    monkeypatch.setattr(
        auth_mod,
        'create_refresh_token',
        AsyncMock(
            return_value=SimpleNamespace(
                refresh_token='refresh-tok',
                refresh_token_expire_time=now + timedelta(days=7),
            )
        ),
    )
    monkeypatch.setattr(
        auth_mod,
        'ctx',
        SimpleNamespace(ip='127.0.0.1', os='Linux', browser='Chrome', device='PC'),
    )

    fake_db = MagicMock()
    fake_db.refresh = AsyncMock()
    response = Response()
    request = Request({'type': 'http', 'scheme': 'http', 'method': 'POST', 'path': '/api/v1/auth/login', 'headers': []})
    bg = BackgroundTasks()

    data = asyncio.run(
        auth_mod.auth_service.login(
            db=fake_db,
            request=request,
            response=response,
            obj=AuthLoginParam(username='alice@cwmda.com', password='secret', uuid='', captcha=''),
            background_tasks=bg,
        )
    )
    assert data.access_token == 'access-tok'
    set_cookies = response.headers.getlist('set-cookie')
    assert any(f'{settings.COOKIE_REFRESH_TOKEN_KEY}=refresh-tok' in c for c in set_cookies)
    assert all('Secure' not in c for c in set_cookies)


def test_login_remember_me_controls_persistent_vs_session_refresh_cookie(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from fastapi import Response
    from starlette.background import BackgroundTasks
    from starlette.requests import Request

    from backend.app.admin.schema.user import AuthLoginParam
    from backend.app.admin.service import auth_service as auth_mod

    now = datetime.now(timezone.utc)
    fake_user = SimpleNamespace(
        id=10,
        uuid='u-10',
        username='bob@cwmda.com',
        nickname='Bob',
        email='bob@cwmda.com',
        phone=None,
        avatar=None,
        status=1,
        is_superuser=False,
        is_staff=True,
        is_multi_login=True,
        dept_id=1,
        join_time=now,
        last_login_time=now,
        dept=None,
        roles=[],
    )

    monkeypatch.setattr(auth_mod, 'load_login_config', AsyncMock())
    monkeypatch.setattr(auth_mod.settings, 'LOGIN_CAPTCHA_ENABLED', False)
    monkeypatch.setattr(auth_mod.auth_service, 'user_verify', AsyncMock(return_value=(fake_user, None)))
    monkeypatch.setattr(auth_mod.user_dao, 'update_login_time', AsyncMock())
    monkeypatch.setattr(
        auth_mod,
        'create_access_token',
        AsyncMock(
            return_value=SimpleNamespace(
                access_token='access-tok',
                access_token_expire_time=now + timedelta(minutes=30),
                session_uuid='sess-2',
            )
        ),
    )
    create_refresh = AsyncMock(
        return_value=SimpleNamespace(
            refresh_token='refresh-tok',
            refresh_token_expire_time=now + timedelta(days=7),
        )
    )
    monkeypatch.setattr(auth_mod, 'create_refresh_token', create_refresh)
    monkeypatch.setattr(
        auth_mod,
        'ctx',
        SimpleNamespace(ip='127.0.0.1', os='Linux', browser='Chrome', device='PC'),
    )

    fake_db = MagicMock()
    fake_db.refresh = AsyncMock()
    request = Request({'type': 'http', 'scheme': 'http', 'method': 'POST', 'path': '/api/v1/auth/login', 'headers': []})

    # remember_me=True -> persistent 7-day cookie (has Max-Age & expires)
    res_persist = Response()
    asyncio.run(
        auth_mod.auth_service.login(
            db=fake_db,
            request=request,
            response=res_persist,
            obj=AuthLoginParam(username='bob@cwmda.com', password='secret', remember_me=True),
            background_tasks=BackgroundTasks(),
        )
    )
    persist_cookie = res_persist.headers.getlist('set-cookie')[-1]
    assert 'Max-Age=' in persist_cookie
    assert create_refresh.await_args.kwargs['remember_me'] is True

    # remember_me=False -> session cookie (no Max-Age, no expires)
    res_session = Response()
    asyncio.run(
        auth_mod.auth_service.login(
            db=fake_db,
            request=request,
            response=res_session,
            obj=AuthLoginParam(username='bob@cwmda.com', password='secret', remember_me=False),
            background_tasks=BackgroundTasks(),
        )
    )
    session_cookie = res_session.headers.getlist('set-cookie')[-1]
    assert 'Max-Age=' not in session_cookie
    assert 'expires=' not in session_cookie.lower()
    assert create_refresh.await_args.kwargs['remember_me'] is False
