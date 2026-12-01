import gzip

from asyncio import CancelledError
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from anyio import CancelScope, Event, sleep_forever
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect
from starlette.types import Message

from backend.app.admin.api.v1.auth import auth
from backend.app.singlecellLab import service
from backend.app.singlecellLab.api.router import router
from backend.common.exception import errors
from backend.common.security.jwt import jwt_encode

HTTPX_CLIENT = httpx.AsyncClient


class ChunkStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.read_count = 0
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self.chunks:
            self.read_count += 1
            yield chunk

    async def aclose(self) -> None:
        self.closed = True


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[SimpleNamespace]:
    menu = SimpleNamespace(name='SinglecellLab', status=1)
    user = SimpleNamespace(id=7, is_superuser=True, roles=[SimpleNamespace(status=1, menus=[menu])])
    authenticate = AsyncMock(return_value=user)
    monkeypatch.setattr(service, 'jwt_authentication', authenticate)
    token = jwt_encode({'sub': '7', 'session_uuid': 'session-a', 'exp': datetime.now(UTC) + timedelta(minutes=5)})
    keyfile = tmp_path / 'proxy.key'
    keyfile.write_text('internal-service-secret\n')
    monkeypatch.setattr(service.settings, 'SINGLECELL_LAB_PROXY_TOKEN_FILE', str(keyfile))
    monkeypatch.setattr(service.settings, 'COOKIE_SECURE', False)
    monkeypatch.setattr(service.settings, 'COOKIE_DOMAIN', None)
    monkeypatch.setattr(service.settings, 'COOKIE_SAMESITE', 'lax')
    upstream_requests = []
    clients = []
    stream = ChunkStream([b'{"ok":', b'true}'])
    state = SimpleNamespace(
        user=user,
        token=token,
        authenticate=authenticate,
        requests=upstream_requests,
        keyfile=keyfile,
        stream=stream,
        response_status=200,
        clients=clients,
        response_headers={'Content-Type': 'application/json', 'Content-Length': '11'},
        connection_error=False,
    )

    def upstream(request: httpx.Request) -> httpx.Response:
        upstream_requests.append(request)
        if state.connection_error:
            raise httpx.ConnectError('unavailable', request=request)
        return httpx.Response(state.response_status, headers=state.response_headers, stream=state.stream)

    def client_factory(**kwargs) -> httpx.AsyncClient:
        client = HTTPX_CLIENT(transport=httpx.MockTransport(upstream), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(service.httpx, 'AsyncClient', client_factory)
    app = FastAPI()
    app.include_router(router)
    app.include_router(auth.router, prefix='/api/v1/auth')

    @app.exception_handler(errors.BaseExceptionError)
    def domain_error(_request: Request, exc: errors.BaseExceptionError) -> JSONResponse:
        return JSONResponse({'error': exc.msg}, status_code=exc.code)

    with TestClient(app) as client:
        client.cookies.set(service.COOKIE_NAME, token, path=service.BASE_PATH)
        state.client = client
        yield state


def test_bridge_cookie_reuses_token_and_expiry(gateway: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service.settings, 'ENVIRONMENT', 'prod')
    response = gateway.client.post(
        '/api/v1/singlecell-lab/session',
        headers={
            'Authorization': f'Bearer {gateway.token}',
            'Origin': 'http://testserver',
        },
    )
    assert response.status_code == 200
    assert response.json()['code'] == 200
    assert response.json()['data'] == {'user_id': 7}
    cookie = SimpleCookie(response.headers['set-cookie'])[service.COOKIE_NAME]
    assert cookie.value == gateway.token
    assert cookie['path'] == service.BASE_PATH
    assert cookie['httponly']
    assert cookie['samesite'] == 'lax'
    assert not cookie['secure']  # Production also serves the intranet over HTTP.
    assert 0 < int(cookie['max-age']) <= 300
    assert response.headers['cache-control'] == 'no-store'
    assert not gateway.requests


def test_bridge_cookie_is_secure_over_https(gateway: SimpleNamespace) -> None:
    response = gateway.client.post(
        'https://testserver/api/v1/singlecell-lab/session',
        headers={
            'Authorization': f'Bearer {gateway.token}',
            'Origin': 'https://testserver',
        },
    )
    assert 'Secure' in response.headers['set-cookie']


def test_missing_cookie_is_unauthorized_even_with_bearer(gateway: SimpleNamespace) -> None:
    gateway.client.cookies.clear()
    response = gateway.client.get('/singlecell-lab/', headers={'Authorization': f'Bearer {gateway.token}'})
    assert response.status_code == 401
    assert not gateway.requests


def test_bridge_does_not_issue_a_cookie_for_expired_token(gateway: SimpleNamespace) -> None:
    expired = jwt_encode({'sub': '7', 'session_uuid': 'old', 'exp': datetime.now(UTC) - timedelta(minutes=1)})
    response = gateway.client.post('/api/v1/singlecell-lab/session', headers={'Authorization': f'Bearer {expired}'})
    assert response.status_code == 401
    assert 'set-cookie' not in response.headers


def test_revoked_cookie_rechecks_existing_login(gateway: SimpleNamespace) -> None:
    gateway.authenticate.side_effect = errors.TokenError(msg='Token 已失效')
    response = gateway.client.get('/singlecell-lab/api/state')
    assert response.status_code == 401
    gateway.authenticate.assert_awaited_once_with(gateway.token)
    assert not gateway.requests


@pytest.mark.parametrize('disabled', ['enabled', 'role', 'menu', 'missing'])
def test_non_admin_is_denied_even_with_menu_assignment(gateway: SimpleNamespace, disabled: str) -> None:
    gateway.user.is_superuser = False
    role = gateway.user.roles[0]
    if disabled == 'role':
        role.status = 0
    elif disabled == 'menu':
        role.menus[0].status = 0
    else:
        role.menus = []
    assert (
        gateway.client.post(
            '/api/v1/singlecell-lab/session',
            headers={
                'Authorization': f'Bearer {gateway.token}',
            },
        ).status_code
        == 403
    )
    assert gateway.client.get('/singlecell-lab/api/state').status_code == 403
    assert not gateway.requests


def test_only_trusted_identity_reaches_fixed_upstream(gateway: SimpleNamespace) -> None:
    response = gateway.client.post(
        '/singlecell-lab/api/jobs?probe=a%2Fb',
        json={'samples': []},
        headers={
            'X-CWMDA-User-ID': '1',
            'X-CWMDA-Is-Admin': '0',
            'X-CWMDA-Proxy-Token': 'forged',
            'Authorization': 'Bearer attacker',
            'X-Forwarded-Host': 'evil.example',
            'Origin': 'http://testserver',
        },
    )
    assert response.status_code == 200
    forwarded = gateway.requests[0]
    assert str(forwarded.url) == 'http://127.0.0.1:18574/api/jobs?probe=a%2Fb'
    assert forwarded.headers['X-CWMDA-User-ID'] == '7'
    assert forwarded.headers['X-CWMDA-Is-Admin'] == '1'
    assert forwarded.headers['X-CWMDA-Proxy-Token'] == 'internal-service-secret'
    assert forwarded.headers['Accept-Encoding'] == 'identity'
    assert forwarded.content == b'{"samples":[]}'
    assert not {'cookie', 'authorization', 'origin', 'x-forwarded-host'} & set(forwarded.headers)
    assert gateway.stream.closed
    assert gateway.clients[0].is_closed


def test_superuser_is_forwarded_as_admin(gateway: SimpleNamespace) -> None:
    gateway.user.is_superuser = True
    gateway.user.roles = []
    assert gateway.client.get('/singlecell-lab/api/state').status_code == 200
    assert gateway.requests[0].headers['X-CWMDA-Is-Admin'] == '1'


@pytest.mark.parametrize(
    'headers',
    [
        {'Origin': 'https://evil.example'},
        {'Origin': 'null'},
        {'Sec-Fetch-Site': 'cross-site'},
    ],
)
def test_cross_origin_writes_are_rejected(gateway: SimpleNamespace, headers: dict[str, str]) -> None:
    assert gateway.client.post('/singlecell-lab/api/jobs', json={}, headers=headers).status_code == 403
    assert (
        gateway.client.post(
            '/api/v1/singlecell-lab/session',
            headers={
                **headers,
                'Authorization': f'Bearer {gateway.token}',
            },
        ).status_code
        == 403
    )
    assert not gateway.requests


def test_non_json_and_oversized_posts_are_rejected(gateway: SimpleNamespace) -> None:
    assert gateway.client.post('/singlecell-lab/api/jobs', data={'value': 'form'}).status_code == 415
    response = gateway.client.post(
        '/singlecell-lab/api/jobs',
        content=b'x' * (service.MAX_BODY_SIZE + 1),
        headers={
            'Content-Type': 'application/json',
        },
    )
    assert response.status_code == 413
    assert not gateway.requests


@pytest.mark.parametrize('path', ['api/%2e%2e/secret', 'api/%252e%252e/secret', 'api/%5csecret', '//evil.example'])
def test_ambiguous_upstream_paths_are_rejected(gateway: SimpleNamespace, path: str) -> None:
    assert gateway.client.get(f'/singlecell-lab/{path}').status_code == 400
    assert not gateway.requests


def test_unlisted_static_directory_is_not_served(gateway: SimpleNamespace) -> None:
    assert gateway.client.get('/singlecell-lab/work/runtime/service/proxy.key').status_code == 404
    assert not gateway.requests


@pytest.mark.anyio
async def test_download_stream_keeps_compression_security_headers_and_lazy_reads(gateway: SimpleNamespace) -> None:
    content = gzip.compress(b'a scientific report')
    gateway.stream = ChunkStream([content[:8], content[8:]])
    gateway.response_headers = {
        'Content-Type': 'text/html',
        'Content-Length': str(len(content)),
        'Content-Encoding': 'gzip',
        'Content-Disposition': 'inline; filename="report.html"',
        'Content-Security-Policy': 'sandbox allow-scripts',
        'Set-Cookie': 'untrusted=value',
        'Connection': 'keep-alive',
    }
    request = Request({
        'type': 'http',
        'method': 'GET',
        'scheme': 'http',
        'path': '/singlecell-lab/api/files/ticket',
        'query_string': b'',
        'headers': [(b'cookie', f'{service.COOKIE_NAME}={gateway.token}'.encode())],
        'server': ('testserver', 80),
    })
    response = await service.proxy(request, 'api/files/ticket')
    assert gateway.stream.read_count == 0
    assert not gateway.clients[0].is_closed
    send = AsyncMock()
    await response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, AsyncMock(), send)
    chunks = [call.args[0]['body'] for call in send.await_args_list if call.args[0].get('body')]
    assert b''.join(chunks) == content
    assert len(chunks) == 2
    assert response.headers['Content-Length'] == str(len(content))
    assert response.headers['Content-Encoding'] == 'gzip'
    assert response.headers['Content-Disposition'] == 'inline; filename="report.html"'
    assert response.headers['Content-Security-Policy'] == 'sandbox allow-scripts'
    assert 'set-cookie' not in response.headers
    assert 'connection' not in response.headers
    assert gateway.stream.closed
    assert gateway.clients[0].is_closed


@pytest.mark.anyio
@pytest.mark.parametrize('disconnect_at', ['http.response.start', 'http.response.body'])
async def test_asgi_send_disconnect_closes_upstream(gateway: SimpleNamespace, disconnect_at: str) -> None:
    request = Request({
        'type': 'http',
        'method': 'GET',
        'scheme': 'http',
        'path': '/singlecell-lab/api/files/ticket',
        'query_string': b'',
        'headers': [(b'cookie', f'{service.COOKIE_NAME}={gateway.token}'.encode())],
        'server': ('testserver', 80),
    })
    response = await service.proxy(request, 'api/files/ticket')

    def disconnect(message: Message) -> None:
        if message['type'] == disconnect_at:
            raise OSError('browser disconnected')

    with pytest.raises(ClientDisconnect):
        await response(
            {'type': 'http', 'asgi': {'spec_version': '2.4'}}, AsyncMock(), AsyncMock(side_effect=disconnect)
        )
    assert gateway.stream.read_count == (1 if disconnect_at == 'http.response.body' else 0)
    assert gateway.stream.closed
    assert gateway.clients[0].is_closed


@pytest.mark.anyio
async def test_asgi_receive_disconnect_closes_upstream(gateway: SimpleNamespace) -> None:
    client = HTTPX_CLIENT()
    upstream = httpx.Response(200, stream=gateway.stream)
    response = service.LabStreamingResponse(upstream, client)
    first_chunk = Event()

    async def send(message: Message) -> None:
        if message['type'] == 'http.response.body':
            first_chunk.set()
            await sleep_forever()

    async def receive() -> Message:
        await first_chunk.wait()
        return {'type': 'http.disconnect'}

    await response({'type': 'http', 'asgi': {'spec_version': '2.3'}}, receive, send)
    assert gateway.stream.closed
    assert client.is_closed


@pytest.mark.anyio
async def test_response_cleanup_survives_request_cancellation(gateway: SimpleNamespace) -> None:
    client = HTTPX_CLIENT()
    response = service.LabStreamingResponse(httpx.Response(200, stream=gateway.stream), client)
    with CancelScope() as scope:

        async def send(_message: Message) -> None:
            scope.cancel()
            await sleep_forever()

        await response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, AsyncMock(), send)
    assert gateway.stream.closed
    assert client.is_closed


@pytest.mark.anyio
async def test_cancellation_before_upstream_headers_closes_client(
    gateway: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(HTTPX_CLIENT, 'send', AsyncMock(side_effect=CancelledError))
    request = Request({
        'type': 'http',
        'method': 'GET',
        'scheme': 'http',
        'path': '/singlecell-lab/',
        'query_string': b'',
        'headers': [(b'cookie', f'{service.COOKIE_NAME}={gateway.token}'.encode())],
        'server': ('testserver', 80),
    })
    with pytest.raises(CancelledError):
        await service.proxy(request, '')
    assert gateway.clients[0].is_closed


def test_head_keeps_status_headers_without_a_body(gateway: SimpleNamespace) -> None:
    gateway.stream = ChunkStream([])
    response = gateway.client.head('/singlecell-lab/index.html')
    assert response.status_code == 200
    assert response.content == b''
    assert response.headers['content-length'] == '11'
    assert gateway.requests[0].method == 'HEAD'
    assert gateway.stream.closed


def test_upstream_error_status_is_preserved(gateway: SimpleNamespace) -> None:
    gateway.response_status = 403
    assert gateway.client.get('/singlecell-lab/api/state').status_code == 403


def test_redirect_does_not_follow_or_expose_another_entry(gateway: SimpleNamespace) -> None:
    gateway.response_status = 302
    gateway.response_headers = {'Location': 'http://evil.example/'}
    response = gateway.client.get('/singlecell-lab/')
    assert response.status_code == 502
    assert 'location' not in response.headers
    assert len(gateway.requests) == 1
    assert gateway.stream.closed
    assert gateway.clients[0].is_closed


def test_missing_proxy_secret_is_503(gateway: SimpleNamespace) -> None:
    gateway.keyfile.unlink()
    assert gateway.client.get('/singlecell-lab/').status_code == 503
    assert not gateway.requests


def test_unavailable_service_is_502(gateway: SimpleNamespace) -> None:
    gateway.connection_error = True
    assert gateway.client.get('/singlecell-lab/').status_code == 502
    assert gateway.clients[0].is_closed


def test_logout_removes_scoped_lab_cookie(gateway: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.auth_service, 'logout', AsyncMock())
    response = gateway.client.post('/api/v1/auth/logout')
    assert response.status_code == 200
    cookie = SimpleCookie(response.headers['set-cookie'])[service.COOKIE_NAME]
    assert cookie['max-age'] == '0'
    assert cookie['path'] == service.BASE_PATH
    assert cookie['httponly']
