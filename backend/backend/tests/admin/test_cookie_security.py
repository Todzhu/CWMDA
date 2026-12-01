from datetime import UTC, datetime

import pytest

from fastapi import Depends, FastAPI, Response
from fastapi.testclient import TestClient
from starlette.requests import Request

from backend.common.exception.errors import ForbiddenError
from backend.common.security.cookie import delete_refresh_cookie, set_refresh_cookie, verify_trusted_browser_origin


def _request(headers: dict[str, str] | None = None) -> Request:
    scope = {
        'type': 'http',
        'method': 'POST',
        'scheme': 'https',
        'path': '/api/v1/auth/refresh',
        'raw_path': b'/api/v1/auth/refresh',
        'query_string': b'',
        'headers': [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
        'client': ('127.0.0.1', 1234),
        'server': ('testserver', 443),
    }
    return Request(scope)


def test_refresh_cookie_allows_intranet_http_in_prod_when_cookie_secure_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr('backend.common.security.cookie.settings.ENVIRONMENT', 'prod')
    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SECURE', False)
    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SAMESITE', 'lax')
    response = Response()

    set_refresh_cookie(response, 'secret', expires=datetime(2026, 9, 1, tzinfo=UTC))

    cookie = next(item for item in response.headers.getlist('set-cookie') if 'secret' in item)
    assert 'HttpOnly' in cookie
    assert 'Secure' not in cookie
    assert 'SameSite=lax' in cookie
    assert 'Path=/api/v1/auth' in cookie


def test_refresh_cookie_is_secure_when_enabled_or_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.common.security.cookie.settings.ENVIRONMENT', 'prod')
    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SECURE', False)
    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SAMESITE', 'lax')

    https_response = Response()
    set_refresh_cookie(
        https_response,
        'secret-https',
        expires=datetime(2026, 9, 1, tzinfo=UTC),
        request=_request(),
    )
    https_cookie = next(item for item in https_response.headers.getlist('set-cookie') if 'secret-https' in item)
    assert 'HttpOnly' in https_cookie
    assert 'Secure' in https_cookie

    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SECURE', True)
    flag_response = Response()
    set_refresh_cookie(flag_response, 'secret-flag', expires=datetime(2026, 9, 1, tzinfo=UTC))
    flag_cookie = next(item for item in flag_response.headers.getlist('set-cookie') if 'secret-flag' in item)
    assert 'Secure' in flag_cookie


def test_refresh_cookie_deletion_uses_same_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.common.security.cookie.settings.ENVIRONMENT', 'prod')
    monkeypatch.setattr('backend.common.security.cookie.settings.COOKIE_SECURE', True)
    response = Response()

    delete_refresh_cookie(response)

    cookies = response.headers.getlist('set-cookie')
    scoped_cookie = next(item for item in cookies if 'Path=/api/v1/auth' in item)
    legacy_cookie = next(item for item in cookies if 'Path=/' in item and 'Path=/api/v1/auth' not in item)
    assert 'Max-Age=0' in scoped_cookie
    assert 'Secure' in scoped_cookie
    assert 'Max-Age=0' in legacy_cookie


@pytest.mark.parametrize('fetch_site', [None, 'same-origin', 'same-site'])
def test_auth_origin_does_not_require_an_allowlist(
    monkeypatch: pytest.MonkeyPatch, fetch_site: str | None,
) -> None:
    monkeypatch.setattr('backend.common.security.cookie.settings.CORS_ALLOWED_ORIGINS', [])
    headers = {'Origin': 'https://new-entry.example:35173'}
    if fetch_site is not None:
        headers['Sec-Fetch-Site'] = fetch_site

    verify_trusted_browser_origin(_request(headers))
    verify_trusted_browser_origin(_request())


def test_auth_origin_rejects_explicit_cross_site_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        'backend.common.security.cookie.settings.CORS_ALLOWED_ORIGINS',
        ['https://app.example.com'],
    )

    with pytest.raises(ForbiddenError):
        verify_trusted_browser_origin(_request({'Sec-Fetch-Site': 'cross-site'}))
    with pytest.raises(ForbiddenError):
        verify_trusted_browser_origin(_request({
            'Origin': 'https://app.example.com', 'Sec-Fetch-Site': 'cross-site',
        }))


def test_origin_guard_injects_request_and_generates_openapi() -> None:
    app = FastAPI()

    @app.get('/probe', dependencies=[Depends(verify_trusted_browser_origin)])
    def probe():
        return {'ok': True}

    schema = app.openapi()
    assert not schema['paths']['/probe']['get'].get('parameters')
    assert TestClient(app).get('/probe').json() == {'ok': True}
    response = TestClient(app).get('/probe', headers={
        'Origin': 'https://new-entry.example:35173', 'Sec-Fetch-Site': 'same-origin',
    })
    assert response.status_code == 200
    assert response.json() == {'ok': True}
