from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Request

if TYPE_CHECKING:
    from datetime import datetime

    from fastapi import Response

from backend.common.exception import errors
from backend.core.conf import settings


def _is_https_request(request: Request | None) -> bool:
    if request is None:
        return False
    if request.url.scheme == 'https':
        return True
    forwarded_proto = request.headers.get('X-Forwarded-Proto', '').split(',')[0].strip().lower()
    return forwarded_proto == 'https'


def _cookie_secure(request: Request | None = None) -> bool:
    # 内网生产环境可能通过 HTTP 提供服务，因此不再把 ENVIRONMENT='prod' 与 Secure 强绑定；
    # 改为由显式 COOKIE_SECURE、实际 HTTPS 请求协议或 SameSite=none 决定。
    return settings.COOKIE_SECURE or _is_https_request(request) or settings.COOKIE_SAMESITE == 'none'


def set_refresh_cookie(
    response: Response,
    value: str,
    *,
    expires: datetime | None = None,
    persistent: bool = True,
    max_age: int | None = None,
    request: Request | None = None,
) -> None:
    secure = _cookie_secure(request)
    if settings.COOKIE_PATH != '/':
        response.delete_cookie(
            settings.COOKIE_REFRESH_TOKEN_KEY,
            path='/',
            domain=settings.COOKIE_DOMAIN,
            secure=secure,
            httponly=True,
            samesite=settings.COOKIE_SAMESITE,
        )
    cookie_kwargs: dict = {
        'key': settings.COOKIE_REFRESH_TOKEN_KEY,
        'value': value,
        'path': settings.COOKIE_PATH,
        'domain': settings.COOKIE_DOMAIN,
        'secure': secure,
        'httponly': True,
        'samesite': settings.COOKIE_SAMESITE,
    }
    if persistent:
        cookie_kwargs['max_age'] = (
            max_age if max_age is not None else settings.COOKIE_REFRESH_TOKEN_EXPIRE_SECONDS
        )
        if expires is not None:
            cookie_kwargs['expires'] = expires
    response.set_cookie(**cookie_kwargs)


def delete_refresh_cookie(response: Response, *, request: Request | None = None) -> None:
    secure = _cookie_secure(request)
    response.delete_cookie(
        settings.COOKIE_REFRESH_TOKEN_KEY,
        path=settings.COOKIE_PATH,
        domain=settings.COOKIE_DOMAIN,
        secure=secure,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
    )
    if settings.COOKIE_PATH != '/':
        response.delete_cookie(
            settings.COOKIE_REFRESH_TOKEN_KEY,
            path='/',
            domain=settings.COOKIE_DOMAIN,
            secure=secure,
            httponly=True,
            samesite=settings.COOKIE_SAMESITE,
        )


def verify_trusted_browser_origin(request: Request) -> None:
    fetch_site = request.headers.get('Sec-Fetch-Site', '').lower()
    if fetch_site == 'cross-site':
        raise errors.ForbiddenError(msg='不允许跨站认证请求')
