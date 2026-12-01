from datetime import UTC, datetime
from pathlib import Path

import httpx

from anyio import CancelScope, to_thread
from fastapi import Request, Response
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from backend.app.admin.schema.user import GetUserInfoWithRelationDetail
from backend.common.exception import errors
from backend.common.security.cookie import verify_trusted_browser_origin
from backend.common.security.jwt import jwt_authentication, jwt_decode
from backend.core.conf import settings

COOKIE_NAME = 'cwmda_singlecell_lab'
BASE_PATH = '/singlecell-lab/'
UPSTREAM = settings.SINGLECELL_LAB_UPSTREAM
MAX_BODY_SIZE = 256 * 1024
REQUEST_HEADERS = {'accept', 'content-type', 'range', 'if-range', 'if-none-match', 'if-modified-since'}
RESPONSE_HEADERS = {
    'content-type',
    'content-length',
    'content-encoding',
    'content-disposition',
    'content-security-policy',
    'content-range',
    'accept-ranges',
    'etag',
    'last-modified',
    'x-content-type-options',
    'referrer-policy',
}


class LabStreamingResponse(StreamingResponse):
    """Keep upstream connections scoped to the browser response, including disconnects."""

    def __init__(self, upstream: httpx.Response, client: httpx.AsyncClient) -> None:
        self.upstream = upstream
        self.client = client
        headers = {key: value for key, value in upstream.headers.items() if key in RESPONSE_HEADERS}
        headers['Cache-Control'] = 'no-store'
        super().__init__(upstream.aiter_raw(), status_code=upstream.status_code, headers=headers)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with CancelScope(shield=True):
                await self.upstream.aclose()
                await self.client.aclose()


async def authenticate(token: str | None) -> GetUserInfoWithRelationDetail:
    if not token:
        raise errors.TokenError(msg='请先登录 CWMDA')
    user = await jwt_authentication(token)
    if not user.is_superuser:
        raise errors.AuthorizationError(msg='仅管理员可访问单细胞实验室')
    return user


def _request_scheme(request: Request) -> str:
    forwarded = request.headers.get('x-forwarded-proto', '').split(',')[0].strip().lower()
    if forwarded in {'http', 'https'}:
        return forwarded
    return request.url.scheme


def verify_write_origin(request: Request) -> None:
    verify_trusted_browser_origin(request)
    # HTTP 内网浏览器可能不发送 Sec-Fetch-Site，仍须检查 Cookie 写操作的 Origin。
    origin = request.headers.get('origin')
    expected = f'{_request_scheme(request)}://{request.url.netloc}'
    if origin and origin != expected:
        raise errors.ForbiddenError(msg='请从 CWMDA 页面操作单细胞实验室')


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    expires = jwt_decode(token).expire_time.astimezone(UTC)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max(0, int((expires - datetime.now(UTC)).total_seconds())),
        expires=expires,
        path=BASE_PATH,
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE or _request_scheme(request) == 'https' or settings.COOKIE_SAMESITE == 'none',
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.headers['Cache-Control'] = 'no-store'


def delete_session_cookie(response: Response, *, request: Request | None = None) -> None:
    is_https = _request_scheme(request) == 'https' if request is not None else False
    response.delete_cookie(
        COOKIE_NAME,
        path=BASE_PATH,
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE or is_https or settings.COOKIE_SAMESITE == 'none',
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )


def validate_path(path: str) -> None:
    if (
        '%' in path
        or '\\' in path
        or path.startswith('/')
        or any(part in {'.', '..'} for part in path.split('/'))
        or any(ord(char) < 32 for char in path)
    ):
        raise errors.HTTPError(code=400, msg='无效的实验室路径')
    if path not in {'', 'index.html', 'favicon.svg'} and not path.startswith(('api/', 'assets/', 'real-results/')):
        raise errors.NotFoundError(msg='实验室资源不存在')


_PROXY_TOKEN_CACHE: tuple[str, int, int, str] | None = None


def _read_proxy_token_sync(token_file: str) -> str:
    global _PROXY_TOKEN_CACHE
    path = Path(token_file)
    stat = path.stat()
    if (
        _PROXY_TOKEN_CACHE is not None
        and _PROXY_TOKEN_CACHE[0] == token_file
        and _PROXY_TOKEN_CACHE[1] == stat.st_mtime_ns
        and _PROXY_TOKEN_CACHE[2] == stat.st_size
    ):
        return _PROXY_TOKEN_CACHE[3]
    token = path.read_text(encoding='utf-8').strip()
    _PROXY_TOKEN_CACHE = (token_file, stat.st_mtime_ns, stat.st_size, token)
    return token


async def read_proxy_token() -> str:
    try:
        token = await to_thread.run_sync(_read_proxy_token_sync, settings.SINGLECELL_LAB_PROXY_TOKEN_FILE)
    except OSError as exc:
        raise errors.HTTPError(code=503, msg='单细胞实验室接入凭据尚未配置') from exc
    if not token:
        raise errors.HTTPError(code=503, msg='单细胞实验室接入凭据尚未配置')
    return token


async def read_submission(request: Request) -> bytes:
    if request.headers.get('content-type', '').partition(';')[0].strip().lower() != 'application/json':
        raise errors.HTTPError(code=415, msg='实验室提交仅接受 JSON')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_SIZE:
            raise errors.PayloadTooLargeError(msg='实验室请求不能超过 256 KiB')
        body.extend(chunk)
    return bytes(body)


async def proxy(request: Request, path: str) -> StreamingResponse:
    user = await authenticate(request.cookies.get(COOKIE_NAME))
    validate_path(path)
    body = b''
    if request.method == 'POST':
        verify_write_origin(request)
        if not path.startswith('api/'):
            raise errors.HTTPError(code=405, msg='此实验室资源不接受提交')
        body = await read_submission(request)
    headers = {key: value for key, value in request.headers.items() if key in REQUEST_HEADERS}
    headers.update({
        'Accept-Encoding': 'identity',
        'X-CWMDA-Proxy-Token': await read_proxy_token(),
        'X-CWMDA-User-ID': str(user.id),
        'X-CWMDA-Is-Admin': '1' if user.is_superuser else '0',
    })
    url = httpx.URL(UPSTREAM).copy_with(path=f'/{path}', query=request.scope['query_string'])
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(180, connect=5),
        follow_redirects=False,
        trust_env=False,
    )
    try:
        upstream_request = client.build_request(request.method, url, headers=headers, content=body)
        upstream = await client.send(upstream_request, stream=True)
    except BaseException as exc:
        # A cancelled request can end before an upstream response exists.
        with CancelScope(shield=True):
            await client.aclose()
        if isinstance(exc, httpx.HTTPError):
            raise errors.GatewayError(msg='单细胞实验室暂时无法连接') from exc
        raise

    # 上游没有跳转业务；拒绝跳转可避免浏览器绕过登录入口或访问其他主机。
    if upstream.is_redirect:
        await upstream.aclose()
        await client.aclose()
        raise errors.GatewayError(msg='单细胞实验室返回了无效跳转')

    return LabStreamingResponse(upstream, client)
