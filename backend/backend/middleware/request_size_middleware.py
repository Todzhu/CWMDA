from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.core.conf import settings
from backend.utils.serializers import MsgSpecJSONResponse


class _RequestBodyTooLargeError(Exception):
    pass


class RequestSizeLimitMiddleware:
    """Reject oversized HTTP request bodies, including chunked bodies."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return

        max_size = self._max_size(scope)
        content_length = self._content_length(scope)
        if content_length is not None and content_length > max_size:
            await self._send_too_large(scope, receive, send, max_size)
            return

        received_size = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_size
            message = await receive()
            if message['type'] == 'http.request':
                received_size += len(message.get('body', b''))
                if received_size > max_size:
                    raise _RequestBodyTooLargeError
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message['type'] == 'http.response.start':
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _RequestBodyTooLargeError:
            if response_started:
                raise
            await self._send_too_large(scope, receive, send, max_size)

    @staticmethod
    def _headers(scope: Scope) -> dict[bytes, bytes]:
        return {key.lower(): value for key, value in scope.get('headers', [])}

    @classmethod
    def _content_length(cls, scope: Scope) -> int | None:
        value = cls._headers(scope).get(b'content-length')
        if value is None:
            return None
        try:
            return max(int(value), 0)
        except ValueError:
            return None

    @classmethod
    def _max_size(cls, scope: Scope) -> int:
        content_type = cls._headers(scope).get(b'content-type', b'').decode('latin-1').partition(';')[0].strip().lower()
        if content_type == 'multipart/form-data':
            return settings.REQUEST_MULTIPART_BODY_SIZE_MAX
        return settings.REQUEST_BODY_SIZE_MAX

    @staticmethod
    def _message(max_size: int) -> str:
        return f'请求体大小超过限制（最大 {max_size} 字节）'

    @classmethod
    async def _send_too_large(cls, scope: Scope, receive: Receive, send: Send, max_size: int) -> None:
        response = MsgSpecJSONResponse(
            status_code=413,
            content={'code': 413, 'msg': cls._message(max_size), 'data': None},
        )
        await response(scope, receive, send)
