import json

import pytest

from starlette.requests import Request

from backend.utils.limiter import login_account_identifier
from backend.utils.request_parse import get_request_ip


def _request(
    *,
    peer: str,
    headers: dict[str, str] | None = None,
    body: bytes = b'',
) -> Request:
    sent = False

    async def receive() -> dict:  # noqa: RUF029
        nonlocal sent
        if sent:
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        sent = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    raw_headers = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'POST',
        'scheme': 'http',
        'path': '/api/v1/auth/login',
        'raw_path': b'/api/v1/auth/login',
        'query_string': b'',
        'headers': raw_headers,
        'client': (peer, 1234),
        'server': ('testserver', 80),
    }
    return Request(scope, receive)


def test_untrusted_peer_cannot_spoof_forwarded_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.utils.request_parse.settings.TRUSTED_PROXY_CIDRS', ['127.0.0.1/32'])
    request = _request(peer='203.0.113.50', headers={'X-Forwarded-For': '1.2.3.4'})

    assert get_request_ip(request) == '203.0.113.50'


def test_trusted_proxy_uses_nearest_untrusted_forwarded_hop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.utils.request_parse.settings.TRUSTED_PROXY_CIDRS', ['127.0.0.1/32'])
    request = _request(
        peer='127.0.0.1',
        headers={'X-Forwarded-For': '1.2.3.4, 203.0.113.50'},
    )

    assert get_request_ip(request) == '203.0.113.50'


def test_trusted_proxy_falls_back_to_x_real_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.utils.request_parse.settings.TRUSTED_PROXY_CIDRS', ['127.0.0.1/32'])
    request = _request(peer='127.0.0.1', headers={'X-Real-IP': '198.51.100.7'})

    assert get_request_ip(request) == '198.51.100.7'


@pytest.mark.anyio
async def test_login_account_identifier_is_account_scoped_not_ip_scoped() -> None:
    body = json.dumps({'username': ' Alice '}).encode()
    first = _request(
        peer='203.0.113.10',
        headers={'Content-Type': 'application/json', 'Content-Length': str(len(body))},
        body=body,
    )
    second = _request(
        peer='203.0.113.11',
        headers={'Content-Type': 'application/json', 'Content-Length': str(len(body))},
        body=body,
    )

    assert await login_account_identifier(first) == await login_account_identifier(second)
