from collections.abc import AsyncGenerator

import pytest

from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from backend.middleware.request_size_middleware import RequestSizeLimitMiddleware


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware)

    @app.post('/echo')
    async def echo(request: Request) -> dict[str, int]:
        return {'size': len(await request.body())}

    return app


@pytest.mark.anyio
async def test_declared_oversized_json_returns_http_413(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.middleware.request_size_middleware.settings.REQUEST_BODY_SIZE_MAX', 4)
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url='http://test') as client:
        response = await client.post('/echo', content=b'12345', headers={'Content-Type': 'application/json'})

    assert response.status_code == 413
    assert response.json()['code'] == 413


@pytest.mark.anyio
async def test_chunked_oversized_body_returns_http_413(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.middleware.request_size_middleware.settings.REQUEST_BODY_SIZE_MAX', 4)

    async def chunks() -> AsyncGenerator[bytes, None]:  # noqa: RUF029
        yield b'123'
        yield b'45'

    async with AsyncClient(transport=ASGITransport(app=_app()), base_url='http://test') as client:
        response = await client.post('/echo', content=chunks(), headers={'Content-Type': 'application/json'})

    assert response.status_code == 413
    assert response.json()['code'] == 413


@pytest.mark.anyio
async def test_multipart_uses_separate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('backend.middleware.request_size_middleware.settings.REQUEST_BODY_SIZE_MAX', 4)
    monkeypatch.setattr('backend.middleware.request_size_middleware.settings.REQUEST_MULTIPART_BODY_SIZE_MAX', 1024)
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url='http://test') as client:
        response = await client.post('/echo', files={'file': ('a.txt', b'12345')})

    assert response.status_code == 200
    assert response.json()['size'] > 5
