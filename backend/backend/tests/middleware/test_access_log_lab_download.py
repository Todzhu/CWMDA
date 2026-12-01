from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from fastapi import Request, Response

from backend.middleware import access_middleware


@pytest.mark.anyio
@pytest.mark.parametrize(
    ('path', 'query', 'logged_path'),
    [
        ('/singlecell-lab/api/files/private-ticket', b'token=also-private', '/singlecell-lab/api/files/[redacted]'),
        ('/ordinary/path', b'search=gene&sort=asc', '/ordinary/path?search=gene&sort=asc'),
        ('/ordinary/path', b'', '/ordinary/path'),
    ],
)
async def test_access_log_hides_lab_ticket_only(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    query: bytes,
    logged_path: str,
) -> None:
    monkeypatch.setattr(access_middleware, 'ctx', SimpleNamespace())
    debug = Mock()
    monkeypatch.setattr(access_middleware.log, 'debug', debug)
    request = Request({
        'type': 'http',
        'method': 'GET',
        'scheme': 'http',
        'path': path,
        'query_string': query,
        'headers': [],
        'server': ('testserver', 80),
    })
    middleware = access_middleware.AccessMiddleware(AsyncMock())
    response = Response()

    assert await middleware.dispatch(request, AsyncMock(return_value=response)) is response

    debug.assert_called_once_with(f'--> 请求开始[{logged_path}]')
