import json
import time

from types import SimpleNamespace

import pytest

from starlette.requests import Request
from starlette.responses import Response
from starlette_context import request_cycle_context

from backend.common.context import ctx
from backend.middleware.opera_log_middleware import OperaLogMiddleware


def _request(
    body: bytes,
    *,
    content_type: str,
    content_length: int | None = None,
) -> Request:
    sent = False

    async def receive() -> dict:  # noqa: RUF029
        nonlocal sent
        if sent:
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        sent = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    headers = [(b'content-type', content_type.encode())]
    if content_length is not None:
        headers.append((b'content-length', str(content_length).encode()))
    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'POST',
        'scheme': 'http',
        'path': '/api/v1/test',
        'raw_path': b'/api/v1/test',
        'query_string': b'',
        'headers': headers,
        'client': ('127.0.0.1', 1234),
        'server': ('testserver', 80),
    }
    return Request(scope, receive)


@pytest.mark.anyio
async def test_multipart_body_is_never_consumed() -> None:
    async def fail_receive() -> dict:  # noqa: RUF029
        raise AssertionError('multipart request body must not be read by operation logging')

    request = _request(b'', content_type='multipart/form-data; boundary=test', content_length=104857600)
    request._receive = fail_receive

    args = await OperaLogMiddleware(None).get_request_args(request)

    assert args == {
        'body': {
            '_omitted': True,
            'content_length': 104857600,
            'content_type': 'multipart/form-data',
            'reason': 'unsupported_content_type',
        }
    }


@pytest.mark.anyio
async def test_large_json_body_is_not_consumed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_receive() -> dict:  # noqa: RUF029
        raise AssertionError('oversized request body must not be read by operation logging')

    monkeypatch.setattr('backend.middleware.opera_log_middleware.settings.OPERA_LOG_BODY_READ_MAX_BYTES', 32)
    request = _request(b'', content_type='application/json', content_length=1024)
    request._receive = fail_receive

    args = await OperaLogMiddleware(None).get_request_args(request)

    assert args == {
        'body': {
            '_omitted': True,
            'content_length': 1024,
            'content_type': 'application/json',
            'reason': 'body_too_large',
        }
    }


@pytest.mark.anyio
async def test_json_logging_redacts_nested_secrets_without_mutating_body() -> None:
    payload = {
        'profile': {
            'password': 'secret',
            'tokens': [{'captcha': '123456'}, {'name': 'safe'}],
        },
        'username': 'alice',
    }
    body = json.dumps(payload).encode()
    request = _request(body, content_type='application/json; charset=utf-8', content_length=len(body))

    args = await OperaLogMiddleware(None).get_request_args(request)

    assert args == {
        'json': {
            'profile': {
                'password': '[REDACTED]',
                'tokens': [{'captcha': '[REDACTED]'}, {'name': 'safe'}],
            },
            'username': 'alice',
        }
    }
    assert json.loads((await request.body()).decode()) == payload


@pytest.mark.anyio
async def test_large_json_values_and_file_contents_are_summarized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.middleware.opera_log_middleware.settings.OPERA_LOG_VALUE_MAX_BYTES', 16)
    payload = {
        'description': 'x' * 40,
        'file_contents': {'matrix': 'gene,cell\nA,1'},
        'small': 'visible',
    }
    body = json.dumps(payload).encode()
    request = _request(body, content_type='application/json', content_length=len(body))

    args = await OperaLogMiddleware(None).get_request_args(request)

    assert args == {
        'json': {
            'description': {'_omitted': True, 'size_bytes': 40, 'type': 'string'},
            'file_contents': {'_omitted': True, 'size_bytes': 27, 'type': 'object'},
            'small': 'visible',
        }
    }


@pytest.mark.anyio
async def test_urlencoded_form_is_logged_without_form_parser() -> None:
    body = b'username=alice&password=secret&tag=one&tag=two'
    request = _request(body, content_type='application/x-www-form-urlencoded', content_length=len(body))

    args = await OperaLogMiddleware(None).get_request_args(request)

    assert args == {
        'form': {
            'password': '[REDACTED]',
            'tag': ['one', 'two'],
            'username': 'alice',
        }
    }


@pytest.mark.anyio
async def test_excluded_route_skips_request_argument_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    request = _request(b'large payload', content_type='application/octet-stream', content_length=13)
    request.scope['path'] = '/api/v1/sys/analysis-tools/tools/data/example.rds'
    request.scope['state'] = {}
    request.scope['user'] = SimpleNamespace(username='alice')

    async def fail_get_request_args(_request: Request) -> None:  # noqa: RUF029
        raise AssertionError('excluded route must not collect request arguments')

    async def call_next(_request: Request) -> Response:  # noqa: RUF029
        return Response()

    middleware = OperaLogMiddleware(None)
    monkeypatch.setattr(middleware, 'get_request_args', fail_get_request_args)

    with request_cycle_context({'X-Request-ID': 'test'}):
        ctx.perf_time = time.perf_counter()
        ctx.ip = '127.0.0.1'
        response = await middleware.dispatch(request, call_next)

    assert response.status_code == 200
