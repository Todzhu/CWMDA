import secrets

from fastapi import Request, Response

from backend.common.exception import errors
from backend.common.security.cookie import _cookie_secure
from backend.core.conf import settings

_KEY = 'fba_oauth2_state'
_PATH = '/api/v1/oauth2'


def set_state_cookie(response: Response, state: str) -> None:
    response.set_cookie(
        _KEY, state, max_age=settings.OAUTH2_STATE_EXPIRE_SECONDS,
        path=_PATH, secure=_cookie_secure(), httponly=True, samesite='lax',
    )


def verify_state_cookie(request: Request, state: str | None) -> None:
    cookie = request.cookies.get(_KEY)
    if not state or not cookie or not secrets.compare_digest(cookie, state):
        raise errors.ForbiddenError(msg='OAuth2 状态与当前浏览器不匹配')


def delete_state_cookie(response: Response) -> None:
    response.delete_cookie(_KEY, path=_PATH, secure=_cookie_secure(), httponly=True, samesite='lax')
